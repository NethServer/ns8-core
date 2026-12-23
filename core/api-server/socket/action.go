/*
 * Copyright (C) 2023 Nethesis S.r.l.
 * http://www.nethesis.it - info@nethesis.it
 *
 * This file is part of NethServer project.
 *
 * NethServer is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as published by
 * the Free Software Foundation, either version 3 of the License,
 * or any later version.
 *
 * NethServer is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with NethServer. If not, see COPYING.
 *
 * author: Edoardo Spadoni <edoardo.spadoni@nethesis.it>
 */

package socket

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"sync"
	"syscall"

	jwt "github.com/appleboy/gin-jwt/v3"
	"github.com/gin-gonic/gin"
	"github.com/olahol/melody"
	"github.com/pkg/errors"

	"github.com/NethServer/ns8-core/core/api-server/methods"
	"github.com/NethServer/ns8-core/core/api-server/middleware"
	"github.com/NethServer/ns8-core/core/api-server/models"
	"github.com/NethServer/ns8-core/core/api-server/utils"
)

func Action(socketAction models.SocketAction, s *melody.Session, wg *sync.WaitGroup) {
	// switch action received
	switch socketAction.Action {
	case "logs-stop":
		// decode data payload into specific action
		var logsAction models.LogsStopAction

		// marshal data payload into json string
		jsonStr, err := json.Marshal(socketAction.Payload)
		if err != nil {
			utils.LogError(errors.Wrap(err, "[SOCKET] error in json marshal logs-stop action"))
		}

		// convert json string into struct
		if errLogsAction := json.Unmarshal(jsonStr, &logsAction); errLogsAction != nil {
			utils.LogError(errors.Wrap(errLogsAction, "[SOCKET] error in Logs action stop json unmarshal"))
		}

		// Lookup the action Pid among the child Pids spawned by the session
		tPid, err := strconv.Atoi(logsAction.Pid)
		if err != nil {
			break
		}
		// If a match is found, the Pid belongs to the session and it can be
		// terminated
		if removeChild(s, tPid) {
			// negative pid terminates the whole process group (PG)
			syscall.Kill(-tPid, syscall.SIGTERM)
			writeSocketResponse(s, "logs-stop", gin.H{"id": logsAction.Id, "pid": logsAction.Pid, "message": "logs follow stopped"})
		}

	case "logs-start":
		// decode data payload into specific action
		var logsAction models.LogsStartAction

		// marshal data payload into json string
		jsonStr, err := json.Marshal(socketAction.Payload)
		if err != nil {
			utils.LogError(errors.Wrap(err, "[SOCKET] error in json marshal logs-start action"))
		}

		// convert json string into struct
		if errLogsAction := json.Unmarshal(jsonStr, &logsAction); errLogsAction != nil {
			utils.LogError(errors.Wrap(errLogsAction, "[SOCKET] error in Logs action start json unmarshal"))
		}

		// s is nil for the local api-server-logs command: a socket session
		// must have sent a valid authorize message
		if s != nil && !validSessionFilter(s) {
			refuseLogsStart(s, logsAction, "not authorized")
			break
		}

		// logs carry the error output of every task: only cluster
		// administrators read them. Roles are read at every request, as
		// they can change while the session is open.
		if s != nil && !sessionIsClusterAdmin(s) {
			refuseLogsStart(s, logsAction, "forbidden")
			break
		}

		if s != nil && logsAction.Mode == "dump" {
			lines, errLines := dumpLines(logsAction.Lines)
			if errLines != nil {
				refuseLogsStart(s, logsAction, errLines.Error())
				break
			}
			logsAction.Lines = strconv.Itoa(lines)
		}

		// count the process before its goroutine starts: requests arriving
		// together must not all pass the limit
		if s != nil && (logsAction.Mode == "tail" || logsAction.Mode == "dump") && !acquireLogcli(s) {
			refuseLogsStart(s, logsAction, "too many log requests running")
			break
		}

		// filter logs params
		var mode = ""
		var from = ""
		var to = ""
		var timezone = "UTC"

		// define basic args and envs
		args := []string{"query", "-q", "--no-labels"}
		envs := []string{}

		// add timezone
		if len(logsAction.TimeZone) > 0 {
			timezone = logsAction.TimeZone
			args = append(args, "--timezone=Local")
			envs = append(envs, "TZ="+timezone)
		}

		if len(logsAction.Instance) > 0 {
			envs = append(envs, "LOKI_INSTANCE="+logsAction.Instance)
		}

		// check date
		if len(logsAction.From) > 0 {
			from = "--from=" + logsAction.From
			args = append(args, from)
		}

		if len(logsAction.To) > 0 {
			to = "--to=" + logsAction.To
			args = append(args, to)
		}

		// switch mode
		switch logsAction.Mode {
		case "tail":
			mode = "-t"
			args = append(args, "--forward")
		case "dump":
			mode = "--limit=" + logsAction.Lines
		}
		args = append(args, mode)

		// Compose and append the query strings to logcli arguments
		args = append(args, buildLogqlQuery(logsAction))

		// define command
		cmd := exec.Command("/usr/local/bin/logcli", args...)

		// add envs
		cmd.Env = append(os.Environ(), envs...)

		// Run cmd in a new process group (PG) to easily send termination signals
		cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true, Pgid: 0}

		if logsAction.Mode == "tail" {
			// execute command follow mode
			go func() {
				// whatever ends the stream - an error, a clean logcli exit,
				// logs-stop - the frontend must leave the follow state
				if s != nil {
					defer func() {
						writeSocketResponse(s, "logs-stop", gin.H{"id": logsAction.Id, "pid": "", "message": "logs follow stopped"})
					}()
					// runs first: the frontend may start a new stream as
					// soon as it reads logs-stop
					defer releaseLogcli(s)
				}

				// stdout and stderr share one pipe: what logcli writes about a
				// failure is log text like any other, and a single descriptor
				// keeps it in order with the lines around it
				pipeReader, pipeWriter, errPipe := os.Pipe()
				if errPipe != nil {
					writeLogsError(s, logsAction.Id, errPipe.Error())
					return
				}
				cmd.Stdout = pipeWriter
				cmd.Stderr = pipeWriter

				// start command
				err = cmd.Start()
				if err != nil {
					pipeWriter.Close()
					pipeReader.Close()
					writeLogsError(s, logsAction.Id, err.Error())
					return
				}

				// the child holds its own copy of the write end: drop ours, or
				// the reader never reaches EOF
				pipeWriter.Close()
				defer pipeReader.Close()

				if s != nil {
					// In a Melody session, store the command pid so it
					// can be killed if connection is closed
					addChild(s, cmd.Process.Pid)
					// melody closes the session before onDisconnect runs:
					// if the pid came too late for onDisconnect, the session
					// is closed here and nobody else will stop the process
					if s.IsClosed() {
						// negative pid terminates the whole process group (PG)
						syscall.Kill(-cmd.Process.Pid, syscall.SIGTERM)
					}
					// send feedback for command received
					writeSocketResponse(s, "logs-start", gin.H{"id": logsAction.Id, "pid": strconv.Itoa(cmd.Process.Pid), "message": ""})
				}

				// read to EOF before Wait: the command output reaches the
				// frontend whole, whether the stream ends well or badly
				wroteOutput := false
				scannerOutput := bufio.NewScanner(pipeReader)
				for scannerOutput.Scan() {
					wroteOutput = true
					if s != nil {
						// the pid matters only in the first logs-start
						// message, where the frontend picks it up to stop
						// the follow later on
						writeSocketResponse(s, "logs-start", gin.H{"id": logsAction.Id, "pid": "", "message": scannerOutput.Text()})
					} else {
						fmt.Println(scannerOutput.Text())
					}
				}

				// use Wait to avoid defunct process when killed
				err = cmd.Wait()
				if s != nil {
					// the process is gone: its pid may be reused
					removeChild(s, cmd.Process.Pid)
				}
				if err != nil {
					// logs-stop kills the process: that exit is expected
					if exitErr, isExitErr := err.(*exec.ExitError); isExitErr {
						if status, isStatus := exitErr.Sys().(syscall.WaitStatus); isStatus && status.Signal() == syscall.SIGTERM {
							return
						}
					}

					// a command that said nothing at all still owes the
					// frontend a reason for the empty output area
					if !wroteOutput {
						writeLogsError(s, logsAction.Id, err.Error())
					}
					return
				}
			}()
		}

		if logsAction.Mode == "dump" {
			go func() {
				out, err := cmd.Output()
				if s != nil {
					// free the slot before answering: the frontend may
					// start a new search as soon as it reads the answer
					releaseLogcli(s)
				}
				if err != nil {
					message := err.Error()
					if exitErr, isExitErr := err.(*exec.ExitError); isExitErr && len(exitErr.Stderr) > 0 {
						message = strings.TrimSpace(string(exitErr.Stderr))
					}
					writeLogsError(s, logsAction.Id, message)
					return
				}

				// reverse logs orders
				logsStrings := strings.Split(string(out), "\n")
				logsStringsR := reverse(logsStrings)
				logsStringsOut := strings.Join(logsStringsR[:], "\n")

				if s != nil {
					writeSocketResponse(s, "logs-start", gin.H{"id": logsAction.Id, "pid": "", "message": logsStringsOut})
				} else {
					fmt.Println(logsStringsOut)
					defer wg.Done()
				}
			}()
		}

	case "authorize":
		authPayload, ok := socketAction.Payload.(map[string]any)
		if !ok {
			utils.LogError(errors.New("Authorize payload is corrupt"))
		}

		// Check "jwt" attribute is a string
		token, ok := authPayload["jwt"].(string)
		if !ok {
			utils.LogError(errors.New("Unknown authorize payload"))
		}

		// Parse "jwt" string and check it is a valid JWT token
		oJwt, err := middleware.InstanceJWT().ParseTokenString(token)
		if err != nil {
			utils.LogError(errors.Wrap(err, "Websocket auth error"))
			oErrorMsg := map[string]string{
				"type":    "authorize-error",
				"payload": middleware.TokenErrorMessage(err),
			}
			jErrorMsg, _ := json.Marshal(oErrorMsg)
			s.Write(jErrorMsg)
			s.CloseWithMsg(melody.FormatCloseMessage(1000, "Bye"))
			break
		}

		// Authentication is successful: store JWT claims to filter Melody
		// sessions:
		mClaims := jwt.ExtractClaimsFromToken(oJwt)

		exp := int64(mClaims["exp"].(float64))

		// Store the session expire timestamp. In case of conversion
		// error, exp is zero.
		s.Set("exp", exp)

		// Store the user name, to check its roles. A token without it
		// stores an empty name, which has no access.
		username, _ := mClaims["id"].(string)
		s.Set("username", username)

		// Do not send back any message to a successfully authorized
		// session, just keep the socket open.
	}
}

// sessionIsClusterAdmin reports whether the session user is a cluster
// administrator. A Redis error denies access.
func sessionIsClusterAdmin(s *melody.Session) bool {
	value, _ := s.Get("username")
	username, _ := value.(string)
	isAdmin, err := methods.IsClusterAdmin(username)
	if err != nil {
		utils.LogError(errors.Wrap(err, "[SOCKET] error reading the roles of "+username))
		return false
	}
	return isAdmin
}

// A failed query is log text like any other: logcli and Loki word it, and the
// frontend prints it in the output area without a case of its own.
func writeLogsError(s *melody.Session, id string, message string) {
	if s == nil {
		// nothing waits for the WaitGroup of the CLI: the exit ends the process
		fmt.Fprintln(os.Stderr, message)
		os.Exit(1)
	}

	writeSocketResponse(s, "logs-start", gin.H{"id": id, "pid": "", "message": message})
}

// A refused logs-start answers like a failed query; a refused follow also
// gets logs-stop, or the frontend stays in the follow state.
func refuseLogsStart(s *melody.Session, logsAction models.LogsStartAction, message string) {
	writeLogsError(s, logsAction.Id, message)
	if logsAction.Mode == "tail" {
		writeSocketResponse(s, "logs-stop", gin.H{"id": logsAction.Id, "pid": "", "message": "logs follow stopped"})
	}
}

// The UI asks for at most 2000 lines (MAX_LINES_LIMIT): a larger dump from
// the socket is lowered to it.
const maxDumpLines = 2000

func dumpLines(lines string) (int, error) {
	n, err := strconv.Atoi(lines)
	if err != nil || n < 1 {
		return 0, errors.New("lines must be a number greater than 0")
	}
	return min(n, maxDumpLines), nil
}

// LogQL strings use Go escape rules: a raw backslash must be doubled.
func escapeLogqlString(s string) string {
	s = strings.ReplaceAll(s, `\`, `\\`)
	return strings.ReplaceAll(s, `"`, `\"`)
}

func buildLogqlQuery(logsAction models.LogsStartAction) string {
	var streamSelector string

	switch logsAction.Entity {
	default:
		streamSelector = `{node_id=~".+"}`

	case "node":
		streamSelector = `{node_id="` + escapeLogqlString(logsAction.EntityName) + `"}`

	case "module":
		streamSelector = `{module_id="` + escapeLogqlString(logsAction.EntityName) + `"}`
	}

	logqlPipeline := ` | json syslog_id="SYSLOG_IDENTIFIER", message="MESSAGE" | line_format "[{{.node_id}}:{{.module_id}}:{{.syslog_id}}] {{.message}}"`

	filter := ""
	if len(logsAction.Filter) > 0 {
		operator := `|=`
		if logsAction.Regexp {
			// a bad pattern is rejected by Loki, which compiles it anyway
			operator = `|~`
		}
		filter = ` ` + operator + ` "` + escapeLogqlString(logsAction.Filter) + `"`
	}

	return streamSelector + logqlPipeline + filter
}

func reverse(ss []string) []string {
	last := len(ss) - 1
	for i := 0; i < len(ss)/2; i++ {
		ss[i], ss[last-i] = ss[last-i], ss[i]
	}

	return ss
}
