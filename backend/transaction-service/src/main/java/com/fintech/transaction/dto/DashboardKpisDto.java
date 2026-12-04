package com.fintech.transaction.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.*;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class DashboardKpisDto {

    @JsonProperty("transactions_24h")
    private long transactions24h;

    @JsonProperty("transactions_trend")
    private String transactionsTrend;

    @JsonProperty("blocked_fraud")
    private long blockedFraud;

    @JsonProperty("blocked_ratio")
    private String blockedRatio;

    @JsonProperty("human_review_queue")
    private long humanReviewQueue;

    @JsonProperty("human_review_trend")
    private String humanReviewTrend;

    @JsonProperty("ml_latency_p95")
    private int mlLatencyP95;

    @JsonProperty("ml_latency_target")
    private int mlLatencyTarget;

    @JsonProperty("pods_running")
    private String podsRunning;

    @JsonProperty("hpa_status")
    private String hpaStatus;
}
