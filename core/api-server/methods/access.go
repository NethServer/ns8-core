/*
 * Copyright (C) 2026 Nethesis S.r.l.
 * SPDX-License-Identifier: AGPL-3.0-or-later
 */

package methods

import (
	"strings"

	"github.com/gin-gonic/gin"
	goredis "github.com/redis/go-redis/v9"

	"github.com/NethServer/ns8-core/core/api-server/redis"
)

// Read access rules, for GET routes and the logs-start WebSocket action:
//
//  1. the cluster agent and the cluster owners read everything;
//  2. a node or module agent reads every task of its own entity, as its
//     Redis ACL on task/<agent_id>/* allows already;
//  3. any other account reads only the tasks it created;
//  4. any account reads its own 2FA settings.
//
// Everything else is denied.

// Gin context keys set by AuthorizeRead for the task handlers
const (
	readAllTasksKey = "read_all_tasks" // bool: rules 1 and 2 apply
	taskReaderKey   = "task_reader"    // string: the caller, for rule 3
)

// IsClusterAdmin reports whether username is the cluster agent or has the
// owner role on the cluster. The role value can be a comma-separated list.
func IsClusterAdmin(username string) (bool, error) {
	if username == "cluster" {
		return true, nil
	}
	if username == "" {
		return false, nil
	}

	redisConnection := redis.Instance()
	defer redisConnection.Close()

	roles, err := redisConnection.HGet(ctx, "roles/"+username, "cluster").Result()
	if err == goredis.Nil {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	for _, role := range strings.Split(roles, ",") {
		if strings.TrimSpace(role) == "owner" {
			return true, nil
		}
	}
	return false, nil
}

// isTaskRoute reports whether the route reads tasks: the task list, the
// status and the context of a task, for any entity.
func isTaskRoute(route string) bool {
	return strings.HasSuffix(route, "/tasks") || strings.Contains(route, "/task/:task_id/")
}

// isSelfServiceRoute reports whether the route reads data of the caller
// only: the handler takes the username from the JWT.
func isSelfServiceRoute(route string) bool {
	return route == "/api/2FA" || route == "/api/2FA/qr-code"
}

// routeEntity returns the agent ID addressed by a task route, like
// "cluster", "node/1" or "module/traefik1".
func routeEntity(c *gin.Context) string {
	switch {
	case strings.HasPrefix(c.FullPath(), "/api/node/"):
		return "node/" + c.Param("node_id")
	case strings.HasPrefix(c.FullPath(), "/api/module/"):
		return "module/" + c.Param("module_id")
	}
	return "cluster"
}

// AuthorizeRead applies the read access rules to a GET request. For task
// routes it stores what the caller can read, then the handler filters the
// tasks by creator if needed. A Redis error denies access.
func AuthorizeRead(c *gin.Context, username string) bool {
	route := c.FullPath()
	if isSelfServiceRoute(route) {
		return true
	}

	c.Set(taskReaderKey, username)
	if isTaskRoute(route) && username == routeEntity(c) {
		c.Set(readAllTasksKey, true)
		return true
	}

	isAdmin, err := IsClusterAdmin(username)
	if err != nil {
		return false
	}
	if isAdmin {
		c.Set(readAllTasksKey, true)
		return true
	}

	return isTaskRoute(route)
}

// canReadAllTasks reports whether AuthorizeRead granted access to every
// task of the route entity.
func canReadAllTasks(c *gin.Context) bool {
	value, _ := c.Get(readAllTasksKey)
	readAll, _ := value.(bool)
	return readAll
}

// isTaskCreator reports whether the caller created the task. The creator
// is the "user" field of the task context: the API server sets it from
// the JWT when the task is created.
func isTaskCreator(c *gin.Context, taskContext any) bool {
	value, _ := c.Get(taskReaderKey)
	reader, _ := value.(string)
	contextMap, _ := taskContext.(map[string]any)
	creator, _ := contextMap["user"].(string)
	return reader != "" && creator == reader
}
