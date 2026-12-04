package com.fintech.transaction.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.*;

import java.util.List;

/**
 * Contrat Human Review Queue enrichi (docs/contracts/human-review-contract.json v1.0.0)
 */
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class HumanReviewItemDto {

    @JsonProperty("tx_id")
    private String txId;

    private ClientInfo client;

    private TransactionInfo transaction;

    @JsonProperty("model_evaluation")
    private ModelEvaluation modelEvaluation;

    @JsonProperty("shap_factors")
    private List<ShapFactor> shapFactors;

    @JsonProperty("queue_sla_remaining_minutes")
    private Integer queueSlaRemainingMinutes;

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    @Builder
    public static class ClientInfo {
        private String id;
        private String name;

        @JsonProperty("account_age_days")
        private Integer accountAgeDays;

        @JsonProperty("total_transactions")
        private Integer totalTransactions;

        @JsonProperty("fraud_history")
        private Integer fraudHistory;

        @JsonProperty("confidence_score")
        private Double confidenceScore;
    }

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    @Builder
    public static class TransactionInfo {
        private Double amount;
        private String currency;
        private String channel;

        @JsonProperty("merchant_category")
        private String merchantCategory;

        private String country;
        private Integer hour;

        @JsonProperty("is_recurring_merchant")
        private Boolean isRecurringMerchant;

        @JsonProperty("three_d_secure_passed")
        private Boolean threeDSecurePassed;

        @JsonProperty("created_at")
        private String createdAt;
    }

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    @Builder
    public static class ModelEvaluation {
        private String decision;

        @JsonProperty("predicted_class")
        private String predictedClass;

        private Double probability;

        @JsonProperty("uncertainty_score")
        private Double uncertaintyScore;

        @JsonProperty("conformal_interval")
        private List<Double> conformalInterval;

        @JsonProperty("model_version")
        private String modelVersion;
    }

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    @Builder
    public static class ShapFactor {
        private String feature;
        private Double contribution;
        private String type; // fraud_risk, safe, neutral
    }
}
