package com.fintech.auth;

import com.fintech.auth.controller.AuthController;
import com.fintech.auth.dto.AuthResponse;
import com.fintech.auth.dto.LoginRequest;
import com.fintech.auth.dto.RefreshTokenRequest;
import com.fintech.auth.security.JwtTokenProvider;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

class AuthControllerTest {

    private JwtTokenProvider tokenProvider;
    private AuthController authController;

    @BeforeEach
    void setUp() {
        tokenProvider = new JwtTokenProvider(
                "404E635266556A586E3272357538782F413F4428472B4B6250645367566B5970",
                3600000L,
                604800000L
        );
        authController = new AuthController(tokenProvider);
    }

    @Test
    @DisplayName("Login attribue les 4 rôles RBAC et renvoie name + refresh_token à plat")
    void testLoginAllFourRoles() {
        Map<String, String> expectedRoles = Map.of(
                "amina@bank-fintech.com", "ANALYST",
                "karim@bank-fintech.com", "RISK_OPS",
                "sofia@bank-fintech.com", "DEV",
                "mehdi@bank-fintech.com", "ADMIN"
        );

        for (Map.Entry<String, String> entry : expectedRoles.entrySet()) {
            ResponseEntity<?> res = authController.login(
                    LoginRequest.builder().email(entry.getKey()).password("pass").build()
            );
            assertEquals(HttpStatus.OK, res.getStatusCode());
            AuthResponse body = assertInstanceOf(AuthResponse.class, res.getBody());
            assertEquals(entry.getValue(), body.getRole());
            assertNotNull(body.getToken());
            assertNotNull(body.getRefreshToken());
            assertNotNull(body.getName());
            assertEquals(3600L, body.getExpiresIn());
        }
    }

    @Test
    @DisplayName("Refresh token valide génère un nouveau couple access/refresh token")
    void testRefreshTokenSuccess() {
        AuthResponse loginBody = (AuthResponse) authController.login(
                LoginRequest.builder().email("amina@bank-fintech.com").password("pass").build()
        ).getBody();
        assertNotNull(loginBody);

        RefreshTokenRequest req = new RefreshTokenRequest();
        req.setRefreshToken(loginBody.getRefreshToken());
        ResponseEntity<?> refreshRes = authController.refreshToken(req);
        assertEquals(HttpStatus.OK, refreshRes.getStatusCode());
        AuthResponse refreshed = assertInstanceOf(AuthResponse.class, refreshRes.getBody());
        assertEquals("ANALYST", refreshed.getRole());
        assertEquals("Amina", refreshed.getName());
        assertNotNull(refreshed.getToken());
        assertNotNull(refreshed.getRefreshToken());
    }

    @Test
    @DisplayName("Refresh token invalide retourne 401 UNAUTHORIZED")
    void testRefreshTokenInvalid() {
        RefreshTokenRequest req = new RefreshTokenRequest();
        req.setRefreshToken("invalid.token");
        ResponseEntity<?> res = authController.refreshToken(req);
        assertEquals(HttpStatus.UNAUTHORIZED, res.getStatusCode());
    }
}
