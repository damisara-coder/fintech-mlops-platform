package com.fintech.gateway;

import com.fintech.gateway.filter.JwtAuthenticationFilter;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;
import org.springframework.mock.web.server.MockServerWebExchange;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.util.Date;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.*;

class JwtAuthenticationFilterTest {

    private static final String SECRET = "404E635266556A586E3272357538782F413F4428472B4B6250645367566B5970";
    private JwtAuthenticationFilter filter;

    @BeforeEach
    void setUp() {
        filter = new JwtAuthenticationFilter(SECRET);
    }

    @Test
    @DisplayName("Routes publiques (/api/v1/auth, /ws/tx, /actuator) passent sans token JWT")
    void testPublicRoutesBypassJwt() {
        for (String path : new String[]{"/api/v1/auth/login", "/ws/tx", "/actuator/health"}) {
            MockServerWebExchange exchange = MockServerWebExchange.from(MockServerHttpRequest.get(path).build());
            AtomicReference<Boolean> called = new AtomicReference<>(false);
            GatewayFilterChain chain = ex -> {
                called.set(true);
                return Mono.empty();
            };

            filter.filter(exchange, chain).block();
            assertTrue(called.get(), "La route publique " + path + " doit passer sans JWT");
        }
    }

    @Test
    @DisplayName("Route sécurisée sans Authorization header retourne 401 UNAUTHORIZED")
    void testMissingTokenReturnsUnauthorized() {
        MockServerWebExchange exchange = MockServerWebExchange.from(
                MockServerHttpRequest.get("/api/v1/transactions/human-review").build()
        );
        GatewayFilterChain chain = ex -> Mono.error(new AssertionError("La chaîne ne doit pas être appelée"));

        filter.filter(exchange, chain).block();
        assertEquals(HttpStatus.UNAUTHORIZED, exchange.getResponse().getStatusCode());
    }

    @Test
    @DisplayName("Token JWT invalide retourne 401 UNAUTHORIZED")
    void testInvalidTokenReturnsUnauthorized() {
        MockServerWebExchange exchange = MockServerWebExchange.from(
                MockServerHttpRequest.get("/api/v1/dashboard/kpis")
                        .header(HttpHeaders.AUTHORIZATION, "Bearer invalid.jwt.token")
                        .build()
        );
        GatewayFilterChain chain = ex -> Mono.error(new AssertionError("La chaîne ne doit pas être appelée"));

        filter.filter(exchange, chain).block();
        assertEquals(HttpStatus.UNAUTHORIZED, exchange.getResponse().getStatusCode());
    }

    @Test
    @DisplayName("Token JWT valide propage X-User-Id et X-User-Role aux microservices")
    void testValidTokenPropagatesIdentityHeaders() {
        SecretKey key = Keys.hmacShaKeyFor(SECRET.getBytes(StandardCharsets.UTF_8));
        String jwt = Jwts.builder()
                .subject("karim@bank-fintech.com")
                .claim("role", "RISK_OPS")
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + 60_000))
                .signWith(key)
                .compact();

        MockServerWebExchange exchange = MockServerWebExchange.from(
                MockServerHttpRequest.get("/api/v1/transactions")
                        .header(HttpHeaders.AUTHORIZATION, "Bearer " + jwt)
                        .build()
        );

        AtomicReference<ServerWebExchange> forwarded = new AtomicReference<>();
        GatewayFilterChain chain = ex -> {
            forwarded.set(ex);
            return Mono.empty();
        };

        filter.filter(exchange, chain).block();

        assertNotNull(forwarded.get());
        assertEquals("karim@bank-fintech.com", forwarded.get().getRequest().getHeaders().getFirst("X-User-Id"));
        assertEquals("RISK_OPS", forwarded.get().getRequest().getHeaders().getFirst("X-User-Role"));
    }
}
