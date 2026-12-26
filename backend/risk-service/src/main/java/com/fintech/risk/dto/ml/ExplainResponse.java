package com.fintech.risk.dto.ml;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.fintech.risk.dto.FactorContribution;
import lombok.*;

import java.util.List;

/**
 * Réponse de FastAPI POST /explain (docs/contracts/explainability-contract.md §2 & §3).
 */
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class ExplainResponse {

    @JsonProperty("shap_factors")
    private List<ShapFactor> shapFactors;

    private List<FactorContribution> factors;

    @JsonProperty("base_value")
    private Double baseValue;

    @JsonProperty("others_sum")
    private Double othersSum;

    @JsonProperty("model_version")
    private String modelVersion;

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
