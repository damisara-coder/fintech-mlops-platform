package com.fintech.transaction.config;

import com.fintech.transaction.model.Transaction;
import com.fintech.transaction.repository.TransactionRepository;
import org.springframework.boot.CommandLineRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;

/**
 * Pré-remplit des transactions réalistes alignées avec customer-service et MOCKS.md
 * afin que le Dashboard et la Human Review Queue soient immédiatement exploitables.
 */
@Configuration
public class TransactionDataInitializer {

    @Bean
    CommandLineRunner initTransactions(TransactionRepository repository) {
        return args -> {
            if (repository.count() == 0) {
                Instant now = Instant.now();

                Transaction tx1 = Transaction.builder()
                        .id("TX-9F219")
                        .accountId("ACC-5521")
                        .amount(new BigDecimal("550.00"))
                        .currency("EUR")
                        .channel("card")
                        .merchantName("ElectroShop Madrid")
                        .merchantCategory("electronics_new")
                        .ipAddress("194.22.10.5")
                        .ipCountry("ES")
                        .ipRisk(new BigDecimal("0.6100"))
                        .status("EVALUATED")
                        .decision("HUMAN_REVIEW")
                        .riskScore(52)
                        .probability(0.52)
                        .uncertaintyScore(0.34)
                        .modelVersion("v4.2")
                        .latencyMs(38)
                        .reviewStatus("PENDING_REVIEW")
                        .createdAt(now.minus(11, ChronoUnit.MINUTES))
                        .build();

                Transaction tx2 = Transaction.builder()
                        .id("TX-8E410")
                        .accountId("ACC-5524")
                        .amount(new BigDecimal("2450.00"))
                        .currency("EUR")
                        .channel("wire")
                        .merchantName("Luxury Watch Dubai")
                        .merchantCategory("jewelry_luxury")
                        .ipAddress("185.44.19.12")
                        .ipCountry("AE")
                        .ipRisk(new BigDecimal("0.4200"))
                        .status("EVALUATED")
                        .decision("HUMAN_REVIEW")
                        .riskScore(61)
                        .probability(0.61)
                        .uncertaintyScore(0.28)
                        .modelVersion("v4.2")
                        .latencyMs(41)
                        .reviewStatus("PENDING_REVIEW")
                        .createdAt(now.minus(6, ChronoUnit.MINUTES))
                        .build();

                Transaction tx3 = Transaction.builder()
                        .id("TX-7A004")
                        .accountId("ACC-5522")
                        .amount(new BigDecimal("12.40"))
                        .currency("EUR")
                        .channel("card")
                        .merchantName("Boulangerie Moreau")
                        .merchantCategory("bakery_groceries")
                        .ipAddress("82.120.14.9")
                        .ipCountry("FR")
                        .ipRisk(new BigDecimal("0.0200"))
                        .status("EVALUATED")
                        .decision("APPROVED")
                        .riskScore(4)
                        .probability(0.04)
                        .uncertaintyScore(0.01)
                        .modelVersion("v4.2")
                        .latencyMs(24)
                        .reviewStatus("NONE")
                        .createdAt(now.minus(25, ChronoUnit.MINUTES))
                        .build();

                Transaction tx4 = Transaction.builder()
                        .id("TX-6B991")
                        .accountId("ACC-5523")
                        .amount(new BigDecimal("8000.00"))
                        .currency("EUR")
                        .channel("wire")
                        .merchantName("Offshore Exchange Ltd")
                        .merchantCategory("wire_transfer_foreign")
                        .ipAddress("91.203.112.4")
                        .ipCountry("PL")
                        .ipRisk(new BigDecimal("0.8900"))
                        .status("EVALUATED")
                        .decision("BLOCKED")
                        .riskScore(97)
                        .probability(0.97)
                        .uncertaintyScore(0.02)
                        .modelVersion("v4.2")
                        .latencyMs(35)
                        .reviewStatus("NONE")
                        .createdAt(now.minus(40, ChronoUnit.MINUTES))
                        .build();

                repository.saveAll(List.of(tx1, tx2, tx3, tx4));
            }
        };
    }
}
