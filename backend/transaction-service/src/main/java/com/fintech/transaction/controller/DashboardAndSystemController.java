package com.fintech.transaction.controller;

import com.fintech.transaction.dto.DashboardKpisDto;
import com.fintech.transaction.dto.SystemHealthDto;
import com.fintech.transaction.service.TransactionProcessingService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Endpoints agrégés pour le Dashboard (Maquette 2) et la console System Health SRE (Maquette 5).
 * Conformes à docs/contracts/openapi-spec.yaml v1.2.0.
 */
@RestController
@RequestMapping("/api/v1")
public class DashboardAndSystemController {

    private final TransactionProcessingService transactionProcessingService;

    public DashboardAndSystemController(TransactionProcessingService transactionProcessingService) {
        this.transactionProcessingService = transactionProcessingService;
    }

    @GetMapping("/dashboard/kpis")
    public ResponseEntity<DashboardKpisDto> getDashboardKpis() {
        return ResponseEntity.ok(transactionProcessingService.getDashboardKpis());
    }

    @GetMapping("/system/health")
    public ResponseEntity<SystemHealthDto> getSystemHealth() {
        return ResponseEntity.ok(transactionProcessingService.getSystemHealth());
    }
}
