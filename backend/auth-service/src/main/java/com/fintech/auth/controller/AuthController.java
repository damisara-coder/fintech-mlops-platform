package com.fintech.auth.controller;

import com.fintech.auth.dto.AuthResponse;
import com.fintech.auth.dto.LoginRequest;
import com.fintech.auth.dto.RefreshTokenRequest;
import com.fintech.auth.security.JwtTokenProvider;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private final JwtTokenProvider tokenProvider;

    public AuthController(JwtTokenProvider tokenProvider) {
        this.tokenProvider = tokenProvider;
    }

    /**
     * Authentification utilisateur et émission du token JWT + Refresh Token
     * Supporte les 4 profils de démonstration (Maquette 1 & §3) :
     * - ANALYST   (amina@bank-fintech.com)
     * - RISK_OPS  (karim@bank-fintech.com)
     * - DEV       (sofia@bank-fintech.com / yanis@bank-fintech.com)
     * - ADMIN     (mehdi@bank-fintech.com)
     */
    @PostMapping("/login")
    public ResponseEntity<?> login(@RequestBody LoginRequest loginRequest) {
        String rawId = loginRequest.getEmail() != null ? loginRequest.getEmail() : loginRequest.getUsername();
        String email = (rawId != null && !rawId.isBlank()) ? rawId : "amina@bank-fintech.com";
        String role = resolveRole(email);
        String name = resolveName(email);
        String defaultOrg = loginRequest.getOrganization() != null ? loginRequest.getOrganization() : "Risk Operations";

        String accessToken = tokenProvider.generateToken(email, role, defaultOrg);
        String refreshToken = tokenProvider.generateRefreshToken(email, role, defaultOrg);

        AuthResponse response = AuthResponse.builder()
                .token(accessToken)
                .refreshToken(refreshToken)
                .role(role)
                .name(name)
                .email(email)
                .organization(defaultOrg)
                .expiresIn(3600L)
                .build();

        return ResponseEntity.ok(response);
    }

    private String resolveRole(String email) {
        if ("amina@bank-fintech.com".equalsIgnoreCase(email)) return "ANALYST";
        if ("karim@bank-fintech.com".equalsIgnoreCase(email)) return "RISK_OPS";
        if ("sofia@bank-fintech.com".equalsIgnoreCase(email) || "yanis@bank-fintech.com".equalsIgnoreCase(email)) return "DEV";
        if ("mehdi@bank-fintech.com".equalsIgnoreCase(email)) return "ADMIN";
        return "ANALYST";
    }

    /**
     * Renouvellement du token d'accès via le refresh token (Tâche P1.3)
     */
    @PostMapping("/refresh")
    public ResponseEntity<?> refreshToken(@RequestBody RefreshTokenRequest request) {
        String refreshToken = request.getRefreshToken();
        if (refreshToken == null || !tokenProvider.validateToken(refreshToken)) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body(Map.of(
                    "error", "Invalid or expired refresh token"
            ));
        }

        String email = tokenProvider.getUsernameFromToken(refreshToken);
        String role = tokenProvider.getRoleFromToken(refreshToken);
        String organization = tokenProvider.getOrganizationFromToken(refreshToken);

        String newAccessToken = tokenProvider.generateToken(email, role, organization);
        String newRefreshToken = tokenProvider.generateRefreshToken(email, role, organization);

        AuthResponse response = AuthResponse.builder()
                .token(newAccessToken)
                .refreshToken(newRefreshToken)
                .role(role)
                .name(resolveName(email))
                .email(email)
                .organization(organization)
                .expiresIn(3600L)
                .build();

        return ResponseEntity.ok(response);
    }

    private String resolveName(String email) {
        if ("amina@bank-fintech.com".equalsIgnoreCase(email)) return "Amina";
        if ("karim@bank-fintech.com".equalsIgnoreCase(email)) return "Karim";
        if ("sofia@bank-fintech.com".equalsIgnoreCase(email)) return "Sofia";
        if ("yanis@bank-fintech.com".equalsIgnoreCase(email)) return "Yanis";
        if ("mehdi@bank-fintech.com".equalsIgnoreCase(email)) return "Mehdi";
        if (email != null && email.contains("@") && email.indexOf('@') > 0) {
            return capitalize(email.substring(0, email.indexOf('@')));
        }
        return "Analyste";
    }

    private String capitalize(String s) {
        if (s == null || s.isEmpty()) return "Analyste";
        return Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }

    /**
     * Validation du token pour l'API Gateway et les microservices
     */
    @GetMapping("/validate")
    public ResponseEntity<?> validateToken(@RequestParam String token) {
        boolean isValid = tokenProvider.validateToken(token);
        if (isValid) {
            return ResponseEntity.ok(Map.of(
                    "valid", true,
                    "email", tokenProvider.getUsernameFromToken(token),
                    "role", tokenProvider.getRoleFromToken(token),
                    "organization", tokenProvider.getOrganizationFromToken(token) != null ? tokenProvider.getOrganizationFromToken(token) : ""
            ));
        } else {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED).body(Map.of("valid", false));
        }
    }
}
