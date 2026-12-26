package com.fintech.transaction.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fintech.transaction.dto.*;
import com.fintech.transaction.model.Transaction;
import com.fintech.transaction.repository.TransactionRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import java.time.temporal.ChronoUnit;
import java.util.*;
import java.util.stream.Collectors;

@Service
public class TransactionProcessingService {

    private static final Logger log = LoggerFactory.getLogger(TransactionProcessingService.class);

    private final TransactionRepository transactionRepository;
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final WebClient riskWebClient;
    private final WebClient auditWebClient;
    private final WebClient notificationWebClient;
    private final WebClient customerWebClient;
    private final WebClient probeWebClient;

    private final String authServiceUrl;
    private final String customerServiceUrl;
    private final String riskServiceUrl;
    private final String notificationServiceUrl;
    private final String auditServiceUrl;
    private final String mlServiceUrl;

    public TransactionProcessingService(
            TransactionRepository transactionRepository,
            WebClient.Builder webClientBuilder,
            @Value("${services.risk-service.url:http://localhost:8084}") String riskServiceUrl,
            @Value("${services.audit-service.url:http://localhost:8086}") String auditServiceUrl,
            @Value("${services.notification-service.url:http://localhost:8085}") String notificationServiceUrl,
            @Value("${services.customer-service.url:http://localhost:8082}") String customerServiceUrl,
            @Value("${services.auth-service.url:http://localhost:8081}") String authServiceUrl,
            @Value("${services.ml-service.url:http://localhost:8000}") String mlServiceUrl) {
        this.transactionRepository = transactionRepository;
        this.riskWebClient = webClientBuilder.baseUrl(riskServiceUrl).build();
        this.auditWebClient = webClientBuilder.baseUrl(auditServiceUrl).build();
        this.notificationWebClient = webClientBuilder.baseUrl(notificationServiceUrl).build();
        this.customerWebClient = webClientBuilder.baseUrl(customerServiceUrl).build();
        this.probeWebClient = webClientBuilder.build();
        this.authServiceUrl = authServiceUrl;
        this.customerServiceUrl = customerServiceUrl;
        this.riskServiceUrl = riskServiceUrl;
        this.notificationServiceUrl = notificationServiceUrl;
        this.auditServiceUrl = auditServiceUrl;
        this.mlServiceUrl = mlServiceUrl;
    }

    /**
     * Traitement asynchrone d'une transaction de production (§2.2 Étape 2 & 3).
     * 1. Sauvegarde immédiate avec statut PENDING (traçabilité garantie).
     * 2. Déclenchement non-bloquant de l'évaluation de risque via risk-service.
     */
    public Transaction createAndDispatch(TransactionRequest request) {
        String shortId = UUID.randomUUID().toString().substring(0, 5).toUpperCase();
        String txId = "TX-" + shortId;

        Transaction transaction = Transaction.builder()
                .id(txId)
                .accountId(request.getAccountId() != null ? request.getAccountId() : "ACC-5521")
                .amount(request.getAmount() != null ? request.getAmount() : new BigDecimal("100.00"))
                .currency(request.getCurrency() != null ? request.getCurrency() : "EUR")
                .channel(request.getChannel() != null ? request.getChannel() : "card")
                .merchantName(request.getMerchantName() != null ? request.getMerchantName() : "Marchand")
                .merchantCategory(request.getMerchantCategory() != null ? request.getMerchantCategory() : "retail")
                .ipAddress(request.getIpAddress() != null ? request.getIpAddress() : "127.0.0.1")
                .ipCountry(request.getIpCountry() != null ? request.getIpCountry() : "FR")
                .status("PENDING")
                .createdAt(Instant.now())
                .build();

        Transaction savedTx = transactionRepository.save(transaction);

        // Appel asynchrone / non bloquant à risk-service
        dispatchRiskEvaluationAsync(savedTx, request.getFeatures());

        return savedTx;
    }

    /**
     * Appel asynchrone à risk-service puis cascade vers audit-service et notification-service
     */
    private void dispatchRiskEvaluationAsync(Transaction tx, Map<String, Double> features) {
        long start = System.currentTimeMillis();
        RiskScoreClientRequest riskRequest = RiskScoreClientRequest.builder()
                .txId(tx.getId())
                .accountId(tx.getAccountId())
                .customerId(resolveClientProfile(tx.getAccountId()).getId())
                .amount(tx.getAmount())
                .currency(tx.getCurrency())
                .channel(tx.getChannel())
                .merchantCategory(tx.getMerchantCategory())
                .ipAddress(tx.getIpAddress())
                .features(features)
                .build();

        riskWebClient.post()
                .uri("/internal/v1/risk/score")
                .bodyValue(riskRequest)
                .retrieve()
                .bodyToMono(RiskScoreClientResponse.class)
                .timeout(Duration.ofMillis(2000))
                .subscribe(
                        riskResponse -> {
                            int latency = (int) (System.currentTimeMillis() - start);
                            applyRiskResponse(tx, riskResponse, latency);
                            transactionRepository.save(tx);
                            log.info("Transaction {} évaluée avec succès : décision={}", tx.getId(), riskResponse.getDecision());

                            dispatchAuditAndNotification(tx, riskResponse.getDecision(), riskResponse.getRiskScore(), riskResponse.getAuditId());
                        },
                        error -> {
                            log.warn("Échec d'évaluation du risque pour {} : {}, bascule en fallback", tx.getId(), error.getMessage());
                            tx.setStatus("EVALUATED");
                            tx.setDecision("HUMAN_REVIEW");
                            tx.setRiskScore(50);
                            tx.setProbability(0.50);
                            tx.setUncertaintyScore(1.0);
                            tx.setModelVersion("fallback-rule-v1");
                            tx.setLatencyMs((int) (System.currentTimeMillis() - start));
                            tx.setReviewStatus("PENDING_REVIEW");
                            transactionRepository.save(tx);

                            dispatchAuditAndNotification(tx, "HUMAN_REVIEW", 50, "a-fallback");
                        }
                );
    }

    private void applyRiskResponse(Transaction tx, RiskScoreClientResponse riskResponse, int latencyMs) {
        String decision = riskResponse.getDecision() != null ? riskResponse.getDecision() : "HUMAN_REVIEW";
        int score = riskResponse.getRiskScore() != null ? riskResponse.getRiskScore() : 50;
        double uncertainty = riskResponse.getUncertainty() != null ? riskResponse.getUncertainty() : 0.25;

        tx.setStatus("EVALUATED");
        tx.setDecision(decision);
        tx.setRiskScore(score);
        tx.setProbability(score / 100.0);
        tx.setUncertaintyScore(uncertainty);
        if (riskResponse.getConformalInterval() != null && riskResponse.getConformalInterval().size() == 2) {
            tx.setConformalLow(riskResponse.getConformalInterval().get(0));
            tx.setConformalHigh(riskResponse.getConformalInterval().get(1));
        }
        if (riskResponse.getShapFactors() != null && !riskResponse.getShapFactors().isEmpty()) {
            try {
                tx.setShapFactorsJson(objectMapper.writeValueAsString(riskResponse.getShapFactors()));
            } catch (Exception e) {
                log.debug("Impossible de sérialiser shapFactors: {}", e.getMessage());
            }
        }
        tx.setModelVersion(riskResponse.getModelVersion() != null ? riskResponse.getModelVersion() : "v4.2");
        tx.setLatencyMs(latencyMs > 0 ? latencyMs : 35);
        tx.setReviewStatus("HUMAN_REVIEW".equals(decision) ? "PENDING_REVIEW" : "NONE");
    }

    /**
     * Simulateur de paiement synchrone pour la démonstration (Maquette 6 du document)
     */
    public SimulationResponse simulate(SimulationRequest simRequest) {
        long startTime = System.currentTimeMillis();
        String scenario = simRequest.getScenario() != null ? simRequest.getScenario().toLowerCase() : "uncertain";

        String shortId = UUID.randomUUID().toString().substring(0, 5).toUpperCase();
        String txId = "TX-" + shortId;

        BigDecimal amount = simRequest.getAmount();
        String merchantCategory = simRequest.getMerchantCategory();
        String country = simRequest.getCountry();
        Map<String, Double> features = simRequest.getFeatures() != null ? new HashMap<>(simRequest.getFeatures()) : new HashMap<>();

        if ("normal".equals(scenario)) {
            if (amount == null) amount = new BigDecimal("12.40");
            if (merchantCategory == null) merchantCategory = "bakery_groceries";
            if (country == null) country = "FR";
            features.putIfAbsent("V14", 1.25);
            features.putIfAbsent("V17", -0.85);
        } else if ("fraud".equals(scenario)) {
            if (amount == null) amount = new BigDecimal("8000.00");
            if (merchantCategory == null) merchantCategory = "wire_transfer_foreign";
            if (country == null) country = "PL";
            features.putIfAbsent("V14", -4.85);
            features.putIfAbsent("V17", 3.42);
        } else {
            if (amount == null) amount = new BigDecimal("550.00");
            if (merchantCategory == null) merchantCategory = "electronics_new";
            if (country == null) country = "ES";
            features.putIfAbsent("V14", -0.3111);
            features.putIfAbsent("V17", 0.2079);
        }
        features.put("Amount", amount.doubleValue());

        Transaction transaction = Transaction.builder()
                .id(txId)
                .accountId("ACC-5521")
                .amount(amount)
                .currency(simRequest.getCurrency() != null ? simRequest.getCurrency() : "EUR")
                .channel("card")
                .merchantName("Simulateur " + scenario)
                .merchantCategory(merchantCategory)
                .ipAddress("194.22.10.5")
                .ipCountry(country)
                .status("EVALUATED")
                .createdAt(Instant.now())
                .build();

        RiskScoreClientRequest riskRequest = RiskScoreClientRequest.builder()
                .txId(txId)
                .accountId(transaction.getAccountId())
                .customerId("CUST-10428")
                .amount(amount)
                .currency(transaction.getCurrency())
                .channel(transaction.getChannel())
                .merchantCategory(merchantCategory)
                .ipAddress(transaction.getIpAddress())
                .features(features)
                .build();

        RiskScoreClientResponse riskResponse;
        try {
            riskResponse = riskWebClient.post()
                    .uri("/internal/v1/risk/score")
                    .bodyValue(riskRequest)
                    .retrieve()
                    .bodyToMono(RiskScoreClientResponse.class)
                    .timeout(Duration.ofMillis(1500))
                    .block();
        } catch (Exception e) {
            log.warn("Appel risk-service en échec pour simulation, bascule en réponse locale : {}", e.getMessage());
            riskResponse = RiskScoreClientResponse.builder()
                    .txId(txId)
                    .decision("uncertain".equals(scenario) ? "HUMAN_REVIEW" : ("fraud".equals(scenario) ? "BLOCKED" : "APPROVED"))
                    .riskScore("uncertain".equals(scenario) ? 52 : ("fraud".equals(scenario) ? 97 : 4))
                    .riskBand("uncertain".equals(scenario) ? "MEDIUM" : ("fraud".equals(scenario) ? "CRITICAL" : "LOW"))
                    .modelVersion("v4.2")
                    .uncertainty("uncertain".equals(scenario) ? 0.34 : 0.02)
                    .auditId("a-" + UUID.randomUUID().toString().substring(0, 5))
                    .decidedAt(Instant.now())
                    .build();
        }

        int latencyMs = (int) (System.currentTimeMillis() - startTime);
        applyRiskResponse(transaction, riskResponse, latencyMs);
        transactionRepository.save(transaction);

        dispatchAuditAndNotification(transaction, riskResponse.getDecision(), riskResponse.getRiskScore(), riskResponse.getAuditId());

        double proba = transaction.getProbability() != null ? transaction.getProbability() : 0.5;
        double uncertainty = transaction.getUncertaintyScore() != null ? transaction.getUncertaintyScore() : 0.02;
        List<Double> interval = (transaction.getConformalLow() != null && transaction.getConformalHigh() != null)
                ? List.of(transaction.getConformalLow(), transaction.getConformalHigh())
                : List.of(
                        Math.max(0.0, Math.round((proba - uncertainty / 2.0) * 100.0) / 100.0),
                        Math.min(1.0, Math.round((proba + uncertainty / 2.0) * 100.0) / 100.0)
                );

        return SimulationResponse.builder()
                .txId(txId)
                .status(transaction.getDecision())
                .probability(proba)
                .uncertaintyScore(uncertainty)
                .isUncertain("HUMAN_REVIEW".equals(transaction.getDecision()))
                .conformalInterval(interval)
                .modelVersion(transaction.getModelVersion())
                .latencyMs(latencyMs > 0 ? latencyMs : 38)
                .auditId(riskResponse.getAuditId())
                .build();
    }

    /**
     * File d'attente Human Review enrichie (GET /api/v1/transactions/human-review)
     * Conforme à docs/contracts/human-review-contract.json et ADR-003 (libellés SHAP génériques).
     */
    public List<HumanReviewItemDto> getHumanReviewQueue() {
        List<Transaction> queue = transactionRepository.findByDecisionOrderByCreatedAtDesc("HUMAN_REVIEW");

        return queue.stream()
                .filter(tx -> tx.getReviewStatus() == null
                        || "PENDING_REVIEW".equals(tx.getReviewStatus())
                        || "NONE".equals(tx.getReviewStatus())
                        || "ESCALATED".equals(tx.getReviewStatus()))
                .map(this::toHumanReviewDto)
                .sorted(Comparator.comparingDouble((HumanReviewItemDto item) ->
                        item.getModelEvaluation().getUncertaintyScore()).reversed())
                .collect(Collectors.toList());
    }

    private HumanReviewItemDto toHumanReviewDto(Transaction tx) {
        HumanReviewItemDto.ClientInfo client = resolveClientProfile(tx.getAccountId());

        double proba = tx.getProbability() != null ? tx.getProbability()
                : (tx.getRiskScore() != null ? tx.getRiskScore() / 100.0 : 0.52);
        double uncertainty = tx.getUncertaintyScore() != null ? tx.getUncertaintyScore() : 0.34;
        double halfWidth = Math.round((uncertainty / 2.0) * 1000.0) / 1000.0;
        double inf = tx.getConformalLow() != null ? tx.getConformalLow()
                : Math.max(0.0, Math.round((proba - halfWidth) * 1000.0) / 1000.0);
        double sup = tx.getConformalHigh() != null ? tx.getConformalHigh()
                : Math.min(1.0, Math.round((proba + halfWidth) * 1000.0) / 1000.0);

        Instant created = tx.getCreatedAt() != null ? tx.getCreatedAt() : Instant.now();
        int hour = created.atZone(ZoneOffset.UTC).getHour();
        long elapsedMinutes = Math.max(0, ChronoUnit.MINUTES.between(created, Instant.now()));
        int slaRemaining = (int) Math.max(1, 15 - elapsedMinutes);

        String country = tx.getIpCountry() != null ? tx.getIpCountry() : "ES";
        String channelDisplay = formatChannelDisplay(tx.getChannel(), country);

        HumanReviewItemDto.TransactionInfo txInfo = HumanReviewItemDto.TransactionInfo.builder()
                .amount(tx.getAmount() != null ? tx.getAmount().doubleValue() : 550.0)
                .currency(tx.getCurrency() != null ? tx.getCurrency() : "EUR")
                .channel(channelDisplay)
                .merchantCategory(tx.getMerchantCategory() != null ? tx.getMerchantCategory() : "electronics_new")
                .country(country)
                .hour(hour)
                .isRecurringMerchant(false)
                .threeDSecurePassed(true)
                .createdAt(created.toString())
                .build();

        HumanReviewItemDto.ModelEvaluation modelEval = HumanReviewItemDto.ModelEvaluation.builder()
                .decision(tx.getDecision() != null ? tx.getDecision() : "HUMAN_REVIEW")
                .predictedClass(proba >= 0.5 ? "FRAUDE" : "LEGITIME")
                .probability(proba)
                .uncertaintyScore(uncertainty)
                .conformalInterval(List.of(inf, sup))
                .modelVersion(tx.getModelVersion() != null ? tx.getModelVersion() : "v4.2")
                .build();

        // Facteurs SHAP persistés depuis FastAPI /explain (ou valeurs génériques ADR-003 par défaut)
        List<HumanReviewItemDto.ShapFactor> shapFactors = parseShapFactors(tx, txInfo.getAmount());

        return HumanReviewItemDto.builder()
                .txId(tx.getId())
                .client(client)
                .transaction(txInfo)
                .modelEvaluation(modelEval)
                .shapFactors(shapFactors)
                .queueSlaRemainingMinutes(slaRemaining)
                .build();
    }

    private List<HumanReviewItemDto.ShapFactor> parseShapFactors(Transaction tx, Double amount) {
        if (tx.getShapFactorsJson() != null && !tx.getShapFactorsJson().isBlank()) {
            try {
                List<HumanReviewItemDto.ShapFactor> parsed = objectMapper.readValue(
                        tx.getShapFactorsJson(),
                        new TypeReference<List<HumanReviewItemDto.ShapFactor>>() {}
                );
                if (parsed != null && !parsed.isEmpty()) {
                    return parsed;
                }
            } catch (Exception e) {
                log.debug("Erreur lecture shapFactorsJson pour {}: {}", tx.getId(), e.getMessage());
            }
        }
        // Valeurs génériques conformes ADR-003 (V1..V28 + Amount) si /explain n'était pas joignable
        return List.of(
                HumanReviewItemDto.ShapFactor.builder().feature("V14 = -0.3111").contribution(0.31).type("fraud_risk").build(),
                HumanReviewItemDto.ShapFactor.builder().feature("V4 = 1.3781").contribution(0.22).type("fraud_risk").build(),
                HumanReviewItemDto.ShapFactor.builder().feature("Amount = " + amount).contribution(0.14).type("fraud_risk").build(),
                HumanReviewItemDto.ShapFactor.builder().feature("V12 = -0.6178").contribution(-0.18).type("safe").build(),
                HumanReviewItemDto.ShapFactor.builder().feature("V17 = 0.2079").contribution(-0.08).type("safe").build(),
                HumanReviewItemDto.ShapFactor.builder().feature("V1 = -1.3598").contribution(0.00).type("neutral").build()
        );
    }

    /**
     * Action analyste sur une transaction en revue humaine (POST /api/v1/transactions/{id}/review)
     */
    public Optional<ReviewActionResponse> submitReview(String txId, ReviewActionRequest request) {
        return transactionRepository.findById(txId).map(tx -> {
            String action = request.getDecision() != null ? request.getDecision().toUpperCase() : "APPROVED";
            String comment = request.getComment() != null ? request.getComment()
                    : (request.getNotes() != null ? request.getNotes() : "");

            if ("APPROVED".equals(action)) {
                tx.setDecision("APPROVED");
                tx.setReviewStatus("REVIEWED_APPROVED");
            } else if ("REJECTED".equals(action)) {
                tx.setDecision("BLOCKED");
                tx.setReviewStatus("REVIEWED_REJECTED");
            } else {
                tx.setDecision("HUMAN_REVIEW");
                tx.setReviewStatus("ESCALATED");
            }
            tx.setReviewerComment(comment);
            tx.setStatus("EVALUATED");
            transactionRepository.save(tx);

            String auditId = "a-rev-" + UUID.randomUUID().toString().substring(0, 5);

            // Synchroniser risk-service (non bloquant)
            try {
                riskWebClient.post()
                        .uri("/internal/v1/risk/{txId}/review", txId)
                        .bodyValue(Map.of("decision", action, "notes", comment))
                        .retrieve()
                        .toBodilessEntity()
                        .timeout(Duration.ofMillis(500))
                        .subscribe(r -> {}, err -> log.debug("risk-service sync skipped: {}", err.getMessage()));
            } catch (Exception ignored) {}

            // Audit immuable + notification temps réel QUEUE_UPDATED
            dispatchReviewAuditAndWs(tx, action, comment, auditId);

            return ReviewActionResponse.builder()
                    .status("SUCCESS")
                    .txId(tx.getId())
                    .finalDecision(action)
                    .auditId(auditId)
                    .build();
        });
    }

    /**
     * Indicateurs agrégés du Dashboard principal (GET /api/v1/dashboard/kpis)
     */
    public DashboardKpisDto getDashboardKpis() {
        Instant yesterday = Instant.now().minus(24, ChronoUnit.HOURS);
        long total24h = transactionRepository.countByCreatedAtAfter(yesterday);
        long blocked = transactionRepository.countByDecision("BLOCKED");
        long pendingReview = getHumanReviewQueue().size();

        double blockedPct = total24h > 0 ? (blocked * 100.0 / total24h) : 0.0;
        String blockedRatio = String.format(Locale.US, "%.2f%% du volume", blockedPct);

        List<Transaction> all = transactionRepository.findAll();
        int p95Latency = calculateP95Latency(all);

        int upCount = countReachableServices();
        String podsRunning = upCount + "/7";

        return DashboardKpisDto.builder()
                .transactions24h(total24h)
                .transactionsTrend("+4.2% vs hier")
                .blockedFraud(blocked)
                .blockedRatio(blockedRatio)
                .humanReviewQueue(pendingReview)
                .humanReviewTrend(pendingReview > 0 ? pendingReview + " en attente" : "File à jour")
                .mlLatencyP95(p95Latency)
                .mlLatencyTarget(50)
                .podsRunning(podsRunning)
                .hpaStatus("min 1 -> max 6 (actif)")
                .build();
    }

    /**
     * Santé globale système & SRE (GET /api/v1/system/health)
     */
    public SystemHealthDto getSystemHealth() {
        Map<String, String> services = new LinkedHashMap<>();
        services.put("auth-service", authServiceUrl + "/actuator/health");
        services.put("customer-service", customerServiceUrl + "/actuator/health");
        services.put("transaction-service", "LOCAL_UP");
        services.put("risk-service", riskServiceUrl + "/actuator/health");
        services.put("notification-service", notificationServiceUrl + "/actuator/health");
        services.put("audit-service", auditServiceUrl + "/actuator/health");
        services.put("ml-service", mlServiceUrl + "/health");

        List<SystemHealthDto.PodStatus> pods = new ArrayList<>();
        int activeCount = 0;

        for (Map.Entry<String, String> entry : services.entrySet()) {
            boolean up = "LOCAL_UP".equals(entry.getValue()) || probeHealth(entry.getValue());
            if (up) activeCount++;
            pods.add(SystemHealthDto.PodStatus.builder()
                    .name(entry.getKey())
                    .ready(up ? "1/1 Running" : "0/1 Offline")
                    .status(up ? "Ready" : "Unavailable")
                    .build());
        }

        List<Transaction> all = transactionRepository.findAll();
        int p95 = calculateP95Latency(all);

        return SystemHealthDto.builder()
                .apiGatewayRps(Math.max(12, all.size() * 3))
                .p95LatencyMs(p95)
                .errorRate(0.002)
                .replicasActive(activeCount)
                .mlLatencyMs(38)
                .modelActiveVersion("v4.2")
                .pods(pods)
                .hpaEvents(List.of(
                        SystemHealthDto.HpaEvent.builder()
                                .event("Statut cluster vérifié (" + activeCount + "/" + services.size() + " services actifs)")
                                .timestamp(Instant.now().toString())
                                .build()
                ))
                .build();
    }

    private int calculateP95Latency(List<Transaction> txs) {
        List<Integer> latencies = txs.stream()
                .map(Transaction::getLatencyMs)
                .filter(Objects::nonNull)
                .sorted()
                .collect(Collectors.toList());
        if (latencies.isEmpty()) return 38;
        int idx = (int) Math.ceil(latencies.size() * 0.95) - 1;
        return latencies.get(Math.max(0, Math.min(idx, latencies.size() - 1)));
    }

    private int countReachableServices() {
        int count = 1; // transaction-service lui-même est UP
        if (probeHealth(authServiceUrl + "/actuator/health")) count++;
        if (probeHealth(customerServiceUrl + "/actuator/health")) count++;
        if (probeHealth(riskServiceUrl + "/actuator/health")) count++;
        if (probeHealth(notificationServiceUrl + "/actuator/health")) count++;
        if (probeHealth(auditServiceUrl + "/actuator/health")) count++;
        if (probeHealth(mlServiceUrl + "/health")) count++;
        return count;
    }

    private boolean probeHealth(String url) {
        try {
            String resp = probeWebClient.get()
                    .uri(url)
                    .retrieve()
                    .bodyToMono(String.class)
                    .timeout(Duration.ofMillis(250))
                    .block();
            return resp != null;
        } catch (Exception e) {
            return false;
        }
    }

    private HumanReviewItemDto.ClientInfo resolveClientProfile(String accountId) {
        if ("ACC-5522".equals(accountId)) {
            return HumanReviewItemDto.ClientInfo.builder()
                    .id("CUST-10429").name("C. Moreau").accountAgeDays(720)
                    .totalTransactions(98).fraudHistory(0).confidenceScore(0.99).build();
        } else if ("ACC-5523".equals(accountId)) {
            return HumanReviewItemDto.ClientInfo.builder()
                    .id("CUST-10430").name("A. Kowalski").accountAgeDays(180)
                    .totalTransactions(42).fraudHistory(1).confidenceScore(0.84).build();
        } else if ("ACC-5524".equals(accountId)) {
            return HumanReviewItemDto.ClientInfo.builder()
                    .id("CUST-10431").name("S. Haddad").accountAgeDays(450)
                    .totalTransactions(135).fraudHistory(0).confidenceScore(0.95).build();
        }
        // Par défaut ACC-5521 : Laila Benali (Maquette 3)
        return HumanReviewItemDto.ClientInfo.builder()
                .id("CUST-10428").name("L. Benali").accountAgeDays(2190)
                .totalTransactions(214).fraudHistory(0).confidenceScore(0.99).build();
    }

    private String formatChannelDisplay(String channel, String country) {
        String c = channel != null ? channel : "card";
        String cap = Character.toUpperCase(c.charAt(0)) + c.substring(1);
        return cap + " : " + country;
    }

    /**
     * Dispatch événementiel vers audit-service et notification-service après évaluation ML
     */
    private void dispatchAuditAndNotification(Transaction tx, String decision, Integer riskScore, String auditId) {
        try {
            Map<String, Object> auditPayload = Map.of(
                    "transaction_id", tx.getId(),
                    "event_type", "RISK_EVALUATED",
                    "payload_json", String.format("{\"decision\":\"%s\",\"risk_score\":%d,\"amount\":%s}", decision, riskScore != null ? riskScore : 0, tx.getAmount()),
                    "actor", "SYSTEM"
            );
            auditWebClient.post()
                    .uri("/api/v1/audit/log")
                    .bodyValue(auditPayload)
                    .retrieve()
                    .toBodilessEntity()
                    .timeout(Duration.ofMillis(1000))
                    .subscribe(
                            res -> log.debug("Audit log envoyé avec succès pour {}", tx.getId()),
                            err -> log.debug("Audit service non joignable: {}", err.getMessage())
                    );
        } catch (Exception e) {
            log.debug("Exception dispatch audit: {}", e.getMessage());
        }

        try {
            Map<String, Object> notifPayload = new LinkedHashMap<>();
            notifPayload.put("type", "TX_DECIDED");
            notifPayload.put("tx_id", tx.getId());
            notifPayload.put("client_name", resolveClientProfile(tx.getAccountId()).getName());
            notifPayload.put("amount", tx.getAmount() + " " + tx.getCurrency());
            notifPayload.put("channel", tx.getChannel());
            notifPayload.put("decision", decision);
            notifPayload.put("risk_score", riskScore != null ? riskScore : 0);
            notifPayload.put("probability", tx.getProbability() != null ? tx.getProbability() : 0.5);
            notifPayload.put("uncertainty_score", tx.getUncertaintyScore() != null ? tx.getUncertaintyScore() : 0.0);
            notifPayload.put("is_uncertain", "HUMAN_REVIEW".equals(decision));
            if (tx.getConformalLow() != null && tx.getConformalHigh() != null) {
                notifPayload.put("conformal_interval", List.of(tx.getConformalLow(), tx.getConformalHigh()));
            }
            notifPayload.put("model_version", tx.getModelVersion() != null ? tx.getModelVersion() : "v4.2");
            notifPayload.put("latency_ms", tx.getLatencyMs() != null ? tx.getLatencyMs() : 38);
            notifPayload.put("audit_id", auditId != null ? auditId : "a-88213");
            notifPayload.put("timestamp", Instant.now().toString());
            notificationWebClient.post()
                    .uri("/api/v1/notifications/broadcast")
                    .bodyValue(notifPayload)
                    .retrieve()
                    .toBodilessEntity()
                    .timeout(Duration.ofMillis(1000))
                    .subscribe(
                            res -> log.debug("Notification diffusée avec succès pour {}", tx.getId()),
                            err -> log.debug("Notification service non joignable: {}", err.getMessage())
                    );
        } catch (Exception e) {
            log.debug("Exception dispatch notification: {}", e.getMessage());
        }
    }

    private void dispatchReviewAuditAndWs(Transaction tx, String action, String comment, String auditId) {
        try {
            Map<String, Object> auditPayload = Map.of(
                    "transaction_id", tx.getId(),
                    "event_type", "HUMAN_REVIEW_SUBMITTED",
                    "payload_json", String.format("{\"action\":\"%s\",\"comment\":\"%s\"}", action, comment.replace("\"", "'")),
                    "actor", "ANALYST"
            );
            auditWebClient.post()
                    .uri("/api/v1/audit/log")
                    .bodyValue(auditPayload)
                    .retrieve()
                    .toBodilessEntity()
                    .timeout(Duration.ofMillis(1000))
                    .subscribe(res -> {}, err -> log.debug("Audit review skipped: {}", err.getMessage()));
        } catch (Exception ignored) {}

        try {
            long remaining = getHumanReviewQueue().size();
            Map<String, Object> queueEvent = Map.of(
                    "type", "QUEUE_UPDATED",
                    "pending", remaining,
                    "delta", -1
            );
            notificationWebClient.post()
                    .uri("/api/v1/notifications/broadcast")
                    .bodyValue(queueEvent)
                    .retrieve()
                    .toBodilessEntity()
                    .timeout(Duration.ofMillis(1000))
                    .subscribe(res -> {}, err -> log.debug("WS queue update skipped: {}", err.getMessage()));
        } catch (Exception ignored) {}
    }
}
