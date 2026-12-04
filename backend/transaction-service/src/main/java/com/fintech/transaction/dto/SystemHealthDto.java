package com.fintech.transaction.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.*;

import java.util.List;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class SystemHealthDto {

    @JsonProperty("api_gateway_rps")
    private int apiGatewayRps;

    @JsonProperty("p95_latency_ms")
    private int p95LatencyMs;

    @JsonProperty("error_rate")
    private double errorRate;

    @JsonProperty("replicas_active")
    private int replicasActive;

    @JsonProperty("ml_latency_ms")
    private int mlLatencyMs;

    @JsonProperty("model_active_version")
    private String modelActiveVersion;

    private List<PodStatus> pods;

    @JsonProperty("hpa_events")
    private List<HpaEvent> hpaEvents;

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    @Builder
    public static class PodStatus {
        private String name;
        private String ready;
        private String status;
    }

    @Getter
    @Setter
    @NoArgsConstructor
    @AllArgsConstructor
    @Builder
    public static class HpaEvent {
        private String event;
        private String timestamp;
    }
}
