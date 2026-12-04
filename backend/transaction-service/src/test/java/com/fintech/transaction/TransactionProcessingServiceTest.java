package com.fintech.transaction;

import com.fintech.transaction.dto.DashboardKpisDto;
import com.fintech.transaction.dto.HumanReviewItemDto;
import com.fintech.transaction.dto.ReviewActionRequest;
import com.fintech.transaction.dto.ReviewActionResponse;
import com.fintech.transaction.dto.SystemHealthDto;
import com.fintech.transaction.model.Transaction;
import com.fintech.transaction.repository.TransactionRepository;
import com.fintech.transaction.service.TransactionProcessingService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.web.reactive.function.client.WebClient;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

class TransactionProcessingServiceTest {

    private TransactionRepository repository;
    private TransactionProcessingService service;

    @BeforeEach
    void setUp() {
        repository = Mockito.mock(TransactionRepository.class);
        service = new TransactionProcessingService(
                repository,
                WebClient.builder(),
                "http://localhost:8084",
                "http://localhost:8086",
                "http://localhost:8085",
                "http://localhost:8082",
                "http://localhost:8081",
                "http://localhost:8000"
        );
    }

    @Test
    @DisplayName("Devrait retourner la file Human Review enrichie triée par incertitude décroissante")
    void testGetHumanReviewQueueEnrichedAndSorted() {
        Transaction txLowUnc = Transaction.builder()
                .id("TX-1")
                .accountId("ACC-5524")
                .amount(new BigDecimal("200.00"))
                .currency("EUR")
                .channel("wire")
                .merchantCategory("retail")
                .ipCountry("AE")
                .decision("HUMAN_REVIEW")
                .probability(0.55)
                .uncertaintyScore(0.21)
                .reviewStatus("PENDING_REVIEW")
                .createdAt(Instant.now())
                .build();

        Transaction txHighUnc = Transaction.builder()
                .id("TX-2")
                .accountId("ACC-5521")
                .amount(new BigDecimal("550.00"))
                .currency("EUR")
                .channel("card")
                .merchantCategory("electronics_new")
                .ipCountry("ES")
                .decision("HUMAN_REVIEW")
                .probability(0.52)
                .uncertaintyScore(0.42)
                .reviewStatus("PENDING_REVIEW")
                .createdAt(Instant.now())
                .build();

        when(repository.findByDecisionOrderByCreatedAtDesc("HUMAN_REVIEW"))
                .thenReturn(List.of(txLowUnc, txHighUnc));

        List<HumanReviewItemDto> queue = service.getHumanReviewQueue();

        assertEquals(2, queue.size());
        assertEquals("TX-2", queue.get(0).getTxId()); // Plus haute incertitude en premier
        assertEquals("L. Benali", queue.get(0).getClient().getName());
        assertNotNull(queue.get(0).getModelEvaluation());
        assertFalse(queue.get(0).getShapFactors().isEmpty());
        assertTrue(queue.get(0).getShapFactors().get(0).getFeature().startsWith("V"));
    }

    @Test
    @DisplayName("Devrait enregistrer la décision humaine sur POST /review")
    void testSubmitReview() {
        Transaction tx = Transaction.builder()
                .id("TX-9F219")
                .accountId("ACC-5521")
                .amount(new BigDecimal("550.00"))
                .currency("EUR")
                .channel("card")
                .decision("HUMAN_REVIEW")
                .reviewStatus("PENDING_REVIEW")
                .build();

        when(repository.findById("TX-9F219")).thenReturn(Optional.of(tx));
        when(repository.save(any(Transaction.class))).thenAnswer(inv -> inv.getArgument(0));
        when(repository.findByDecisionOrderByCreatedAtDesc("HUMAN_REVIEW")).thenReturn(List.of());

        ReviewActionRequest req = ReviewActionRequest.builder()
                .decision("APPROVED")
                .comment("Client vérifié par téléphone")
                .build();

        Optional<ReviewActionResponse> resp = service.submitReview("TX-9F219", req);

        assertTrue(resp.isPresent());
        assertEquals("SUCCESS", resp.get().getStatus());
        assertEquals("APPROVED", resp.get().getFinalDecision());
        assertEquals("APPROVED", tx.getDecision());
        assertEquals("REVIEWED_APPROVED", tx.getReviewStatus());
    }

    @Test
    @DisplayName("Devrait agréger les KPIs Dashboard et System Health")
    void testDashboardKpisAndSystemHealth() {
        when(repository.countByCreatedAtAfter(any())).thenReturn(120L);
        when(repository.countByDecision("BLOCKED")).thenReturn(3L);
        when(repository.findByDecisionOrderByCreatedAtDesc("HUMAN_REVIEW")).thenReturn(List.of());
        when(repository.findAll()).thenReturn(List.of());

        DashboardKpisDto kpis = service.getDashboardKpis();
        assertEquals(120L, kpis.getTransactions24h());
        assertEquals(3L, kpis.getBlockedFraud());
        assertEquals(0L, kpis.getHumanReviewQueue());

        SystemHealthDto health = service.getSystemHealth();
        assertNotNull(health.getPods());
        assertEquals(7, health.getPods().size());
    }
}
