package com.fintech.transaction.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.*;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class ReviewActionResponse {

    private String status;

    @JsonProperty("tx_id")
    private String txId;

    @JsonProperty("final_decision")
    private String finalDecision;

    @JsonProperty("audit_id")
    private String auditId;
}
