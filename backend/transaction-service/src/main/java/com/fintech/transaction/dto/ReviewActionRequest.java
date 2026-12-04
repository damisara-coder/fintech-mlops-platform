package com.fintech.transaction.dto;

import lombok.*;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class ReviewActionRequest {
    private String decision; // APPROVED, REJECTED, ESCALATED
    private String comment;
    private String notes; // Alias optionnel pour compatibilité
}
