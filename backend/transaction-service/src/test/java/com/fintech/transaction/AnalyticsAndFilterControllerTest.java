package com.fintech.transaction;

import com.fintech.transaction.controller.AnalyticsController;
import com.fintech.transaction.controller.TransactionController;
import com.fintech.transaction.model.Transaction;
import com.fintech.transaction.repository.TransactionRepository;
import com.fintech.transaction.service.TransactionProcessingService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AnalyticsAndFilterControllerTest {

    @Test
    @DisplayName("GET /api/v1/transactions?status=HUMAN_REVIEW filtre sur la colonne decision")
    void testTransactionFilterSupportsDecisionValues() {
        TransactionRepository repo = Mockito.mock(TransactionRepository.class);
        TransactionProcessingService service = Mockito.mock(TransactionProcessingService.class);
        TransactionController controller = new TransactionController(repo, service);

        Transaction hrTx = Transaction.builder().id("TX-1").decision("HUMAN_REVIEW").status("EVALUATED").build();
        when(repo.findByDecisionOrderByCreatedAtDesc("HUMAN_REVIEW")).thenReturn(List.of(hrTx));

        ResponseEntity<List<Transaction>> res = controller.getAllTransactions("HUMAN_REVIEW", null, 50);

        assertEquals(HttpStatus.OK, res.getStatusCode());
        assertEquals(1, res.getBody().size());
        verify(repo, times(1)).findByDecisionOrderByCreatedAtDesc("HUMAN_REVIEW");
        verify(repo, never()).findByStatusOrderByCreatedAtDesc(any());
    }

    @Test
    @DisplayName("AnalyticsController valide method/dimensions et renvoie du JSON valide")
    void testAnalyticsValidationAndEndpoints() {
        AnalyticsController controller = new AnalyticsController("../ml-research/artifacts");

        ResponseEntity<String> invalidMethod = controller.getProjection("invalid", 2);
        assertEquals(HttpStatus.BAD_REQUEST, invalidMethod.getStatusCode());

        ResponseEntity<String> invalidDim = controller.getProjection("umap", 4);
        assertEquals(HttpStatus.BAD_REQUEST, invalidDim.getStatusCode());

        ResponseEntity<String> umap = controller.getProjection("umap", 2);
        assertEquals(HttpStatus.OK, umap.getStatusCode());
        assertNotNull(umap.getBody());

        assertEquals(HttpStatus.OK, controller.getBenchmarkStats().getStatusCode());
        assertEquals(HttpStatus.OK, controller.getShapGlobal().getStatusCode());
        assertEquals(HttpStatus.OK, controller.getUncertaintyMetrics().getStatusCode());
    }
}
