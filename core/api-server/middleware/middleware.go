/*
 * Copyright (C) 2021 Nethesis S.r.l.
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
 * along with NethServer.  If not, see COPYING.
 *
 * author: Edoardo Spadoni <edoardo.spadoni@nethesis.it>
 */

package middleware

import (
	"context"
	"fmt"
	"net/http"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/pkg/errors"

	"github.com/fatih/structs"
	"github.com/gin-gonic/gin"
	"github.com/gin-gonic/gin/binding"
	"golang.org/x/time/rate"

	jwt "github.com/appleboy/gin-jwt/v3"
	"github.com/appleboy/gin-jwt/v3/core"
	gojwt "github.com/golang-jwt/jwt/v5"

	"github.com/NethServer/ns8-core/core/api-server/audit"
	"github.com/NethServer/ns8-core/core/api-server/configuration"
	"github.com/NethServer/ns8-core/core/api-server/methods"
	"github.com/NethServer/ns8-core/core/api-server/models"
	"github.com/NethServer/ns8-core/core/api-server/response"
	"github.com/NethServer/ns8-core/core/api-server/utils"
)

// BodyLimit caps the number of bytes read from the request body before
// binding, so unauthenticated routes cannot force large allocations
// ahead of credential validation (see GHSA-3v6g-pgp9-cmm7).
func BodyLimit(limitBytes int64) gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, limitBytes)
		c.Next()
	}
}

const rateLimiterStaleAfter = 3 * time.Minute
const rateLimiterCleanupInterval = time.Minute

type rateLimiterVisitor struct {
	limiter  *rate.Limiter
	lastSeen time.Time
}

// RateLimiter throttles requests per client IP with a token-bucket limiter,
// so an unauthenticated route cannot be flooded with enough concurrent
// requests to exhaust memory before BodyLimit's per-request cap can help
// (BodyLimit bounds one request's body, not how many requests run at once).
// rps is the sustained rate and burst the number of requests allowed instantly.
func RateLimiter(rps rate.Limit, burst int) gin.HandlerFunc {
	// A zero-capacity bucket can never accumulate the whole token a request
	// needs, so it would reject everything: "0 disables" only holds for rps.
	if burst < 1 {
		burst = 1
	}

	visitors := make(map[string]*rateLimiterVisitor)
	var mu sync.Mutex

	go func() {
		for {
			time.Sleep(rateLimiterCleanupInterval)
			mu.Lock()
			for ip, v := range visitors {
				if time.Since(v.lastSeen) > rateLimiterStaleAfter {
					delete(visitors, ip)
				}
			}
			mu.Unlock()
		}
	}()

	return func(c *gin.Context) {
		ip := c.ClientIP()

		mu.Lock()
		v, exists := visitors[ip]
		if !exists {
			v = &rateLimiterVisitor{limiter: rate.NewLimiter(rps, burst)}
			visitors[ip] = v
		}
		v.lastSeen = time.Now()
		limiter := v.limiter
		mu.Unlock()

		if !limiter.Allow() {
			// The rate is configured as a positive integer, so a token always
			// refills within a second and Retry-After, which is expressed in
			// whole seconds, is always 1.
			c.Header("Retry-After", "1")
			c.JSON(http.StatusTooManyRequests, gin.H{"code": http.StatusTooManyRequests, "message": "too many requests", "data": nil})
			c.Abort()
			return
		}

		c.Next()
	}
}

type login struct {
	Username string `form:"username" json:"username" binding:"required"`
	Password string `form:"password" json:"password" binding:"required"`
	Otp      string `form:"otp" json:"otp,omitempty"`
}

var jwtMiddleware *jwt.GinJWTMiddleware
var identityKey = "id"

const jwtRealm = "nethserver"

// noRefreshTokenStore discards the refresh tokens that gin-jwt v3
// generates on every login. The API has no refresh endpoint and never
// returns refresh tokens to clients, so storing them would only make
// the default in-memory store grow for each login.
type noRefreshTokenStore struct{}

func (noRefreshTokenStore) Set(ctx context.Context, token string, userData any, expiry time.Time) error {
	return nil
}

func (noRefreshTokenStore) Get(ctx context.Context, token string) (any, error) {
	return nil, core.ErrRefreshTokenNotFound
}

func (noRefreshTokenStore) Delete(ctx context.Context, token string) error {
	return nil
}

func (noRefreshTokenStore) Cleanup(ctx context.Context) (int, error) {
	return 0, nil
}

func (noRefreshTokenStore) Count(ctx context.Context) (int, error) {
	return 0, nil
}

// TokenErrorMessage returns the message of a token validation error as
// gin-jwt v2 (golang-jwt v4) worded it, so clients matching on it, like
// the UI check for "Token is expired", keep working.
func TokenErrorMessage(err error) string {
	switch {
	case errors.Is(err, jwt.ErrExpiredToken), errors.Is(err, gojwt.ErrTokenExpired):
		return "Token is expired"
	case errors.Is(err, gojwt.ErrTokenNotValidYet):
		return "Token is not valid yet"
	case errors.Is(err, jwt.ErrInvalidSigningAlgorithm):
		return jwt.ErrInvalidSigningAlgorithm.Error()
	case errors.Is(err, gojwt.ErrSignatureInvalid):
		return gojwt.ErrSignatureInvalid.Error()
	case errors.Is(err, gojwt.ErrTokenMalformed):
		return strings.TrimPrefix(err.Error(), gojwt.ErrTokenMalformed.Error()+": ")
	}
	return err.Error()
}

func InstanceJWT() *jwt.GinJWTMiddleware {
	if jwtMiddleware == nil {
		jwtMiddleware := InitJWT()
		return jwtMiddleware
	}
	return jwtMiddleware
}

func InitJWT() *jwt.GinJWTMiddleware {
	// define jwt middleware
	authMiddleware, errDefine := jwt.New(&jwt.GinJWTMiddleware{
		Realm:             jwtRealm,
		Key:               []byte(configuration.Config.Secret),
		Timeout:           time.Hour * 24 * 14, // 2 weeks
		IdentityKey:       identityKey,
		RefreshTokenStore: noRefreshTokenStore{},
		Authenticator: func(c *gin.Context) (any, error) {
			// check login credentials exists
			var loginVals login
			if err := c.ShouldBind(&loginVals); err != nil {
				return "", jwt.ErrMissingLoginValues
			}

			// set login credentials
			username := loginVals.Username
			password := loginVals.Password
			otpValue := loginVals.Otp

			// check if redis is running
			if !methods.RedisLive() {
				return nil, errors.New("redis is not running")
			}

			// check login with redis
			err := methods.RedisAuthentication(username, password)
			if err != nil {
				utils.LogError(errors.Wrap(err, "[AUTH] redis authentication failed for user "+username))
				return nil, jwt.ErrFailedAuthentication
			}

			otpNeed := methods.Needs2faCheck(username)
			if otpNeed && otpValue == "" {
				return nil, errors.New("missing OTP value")
			}

			otpPassClaim := false
			if otpNeed {
				if !methods.CheckOTP(username, otpValue) {
					err := errors.New("OTP check failed")
					utils.LogError(errors.Wrap(err, "[AUTH] login-fail(OTP) "+generateLogMessage(c, username, otpNeed)))
					return nil, err
				}
				otpPassClaim = true // claim that 2FA is enabled and used
			}

			// check source IP against per-user allowed networks
			allowedNetworks := methods.GetUserNetworks(username)
			if !methods.CheckIPAllowed(c.ClientIP(), allowedNetworks) {
				utils.LogError(errors.New("[AUTH] login-denied (IP not allowed) " + generateLogMessage(c, username, otpNeed)))
				return nil, jwt.ErrFailedAuthentication
			}

			// Login is successful. Middleware returns a JWT.
			// store login action
			auditData := models.Audit{
				ID:        0,
				User:      username,
				Action:    "login-ok",
				Data:      "",
				Timestamp: time.Now().UTC(),
			}
			audit.Store(auditData)

			utils.LogError(errors.New("[AUTH] login-ok " + generateLogMessage(c, username, otpNeed)))

			// return user auth model
			return &models.UserAuthorizations{
				Username: username,
				OtpPass:  otpPassClaim, // true if OTP passed, false if OTP is not needed
			}, nil

		},
		PayloadFunc: func(data any) gojwt.MapClaims {
			// read current user
			if user, ok := data.(*models.UserAuthorizations); ok {
				// create claims map
				return gojwt.MapClaims{
					identityKey: user.Username,
					"role":      "",
					"actions":   []string{},
					"2fa":       user.OtpPass, // OTP value check result: true=success, false=not needed
				}
			}

			// return claims map
			return gojwt.MapClaims{}
		},
		IdentityHandler: func(c *gin.Context) any {
			// gin-jwt v3 LogoutHandler runs this handler if the request
			// carries a valid token. Logout needs no identity: skip the
			// Redis lookups, as gin-jwt v2 did.
			if c.FullPath() == "/api/logout" {
				return nil
			}

			// handle identity and extract claims
			claims := jwt.ExtractClaims(c)

			// handle authorizations
			userAuthorizations, err := methods.RedisAuthorization(claims[identityKey].(string), c)
			if err != nil {
				utils.LogError(errors.Wrap(err, "[AUTH] error retrieving user authorizations"))
			}

			// create user object
			user := &models.UserAuthorizations{
				Username:        claims[identityKey].(string),
				Role:            userAuthorizations.Role,
				Actions:         userAuthorizations.Actions,
				AllowedNetworks: methods.GetUserNetworks(claims[identityKey].(string)),
			}

			// return user
			return user
		},
		Authorizer: func(c *gin.Context, data any) bool {
			// extract data payload and check authorizations
			if v, ok := data.(*models.UserAuthorizations); ok {
				// enforce IP allowlist on every request
				if !methods.CheckIPAllowed(c.ClientIP(), v.AllowedNetworks) {
					utils.LogError(errors.New("[AUTH] request denied (IP not allowed) for user " + v.Username))
					return false
				}

				// GET requests follow the read access rules
				if c.Request.Method == "GET" {
					return methods.AuthorizeRead(c, v.Username)
				}

				// bypass for 2FA apis
				if c.Request.Method == "POST" && c.Request.RequestURI == "/api/2FA" {
					return true
				}
				if c.Request.Method == "DELETE" && c.Request.RequestURI == "/api/2FA" {
					return true
				}
				authorizedActions := v.Actions

				// extract task obj
				var jsonTask models.Task
				errJson := c.ShouldBindBodyWith(&jsonTask, binding.JSON)
				if errJson != nil {
					utils.LogError(errors.Wrap(errJson, "[AUTH] error unmarshalling task obj"))
					return false
				}

				// check action authorization
				actionAllowed := false
				for _, authorizedAction := range authorizedActions {
					actionAllowed, _ = filepath.Match(authorizedAction, jsonTask.Action)
					if actionAllowed {
						break
					}
				}

				return actionAllowed
			}

			// store auth action
			auditData := models.Audit{
				ID:        0,
				User:      data.(*models.UserAuthorizations).Username,
				Action:    "auth-fail",
				Data:      "",
				Timestamp: time.Now().UTC(),
			}
			audit.Store(auditData)

			// not authorized
			return false
		},
		LoginResponse: func(c *gin.Context, token *core.Token) {
			c.JSON(200, gin.H{"code": 200, "expire": time.Unix(token.ExpiresAt, 0), "token": token.AccessToken})
		},
		LogoutResponse: func(c *gin.Context) {
			c.JSON(200, gin.H{"code": 200})
		},
		HTTPStatusMessageFunc: func(c *gin.Context, e error) string {
			return TokenErrorMessage(e)
		},
		Unauthorized: func(c *gin.Context, code int, message string) {
			// keep the gin-jwt v2 header value
			c.Header("WWW-Authenticate", "JWT realm="+jwtRealm)

			if message == "redis is not running" {
				c.JSON(503, structs.Map(response.StatusServiceUnavailable{
					Code:    503,
					Message: message,
					Data:    nil,
				}))
				return
			}

			c.JSON(code, structs.Map(response.StatusUnauthorized{
				Code:    code,
				Message: message,
				Data:    nil,
			}))
			return
		},
		TokenLookup:   "header: Authorization, query: jwt",
		TokenHeadName: "Bearer",
		TimeFunc:      time.Now,
	})

	// check middleware errors
	if errDefine != nil {
		utils.LogError(errors.Wrap(errDefine, "[AUTH] middleware definition error"))
	}

	// init middleware
	errInit := authMiddleware.MiddlewareInit()

	// check error on initialization
	if errInit != nil {
		utils.LogError(errors.Wrap(errInit, "[AUTH] middleware initialization error"))
	}

	// return object
	return authMiddleware
}

func generateLogMessage(c *gin.Context, username string, otpNeed bool) string {
	ipSource := c.ClientIP()
	return fmt.Sprintf("user=%s source=%s 2fa=%t", username, ipSource, otpNeed)
}
