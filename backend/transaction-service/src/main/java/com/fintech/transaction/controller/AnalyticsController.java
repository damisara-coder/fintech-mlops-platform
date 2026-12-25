package com.fintech.transaction.controller;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Expose les artefacts analytiques statiques produits par Profil 2 (UMAP/t-SNE/PCA,
 * tests statistiques Friedman/Wilcoxon, SHAP global et calibration MAPIE) à Profil 4.
 * Conforme à docs/contracts/projections-contract.md §3 et openapi-spec.yaml.
 */
@RestController
@RequestMapping("/api/v1/analytics")
public class AnalyticsController {

    private static final Set<String> ALLOWED_METHODS = Set.of("umap", "tsne", "pca");
    private static final Set<Integer> ALLOWED_DIMENSIONS = Set.of(2, 3);

    private final Path artifactsBaseDir;

    public AnalyticsController(
            @Value("${services.analytics.artifacts-dir:../ml-research/artifacts}") String artifactsDir) {
        this.artifactsBaseDir = Paths.get(artifactsDir).normalize();
    }

    @GetMapping(value = "/umap", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> getProjection(
            @RequestParam(defaultValue = "umap") String method,
            @RequestParam(defaultValue = "2") int dimensions) {

        String cleanMethod = method != null ? method.trim().toLowerCase() : "umap";
        if (!ALLOWED_METHODS.contains(cleanMethod) || !ALLOWED_DIMENSIONS.contains(dimensions)) {
            return ResponseEntity.badRequest()
                    .contentType(MediaType.APPLICATION_JSON)
                    .body("{\"error\":\"Paramètres invalides. method in [umap, tsne, pca], dimensions in [2, 3].\"}");
        }

        String fileName = String.format("projection_%s_%dd.json", cleanMethod, dimensions);
        return readArtifactOrFallback(
                List.of("projections/" + fileName),
                "{\"method\":\"" + cleanMethod.toUpperCase() + "\",\"dimensions\":" + dimensions
                        + ",\"total_points\":0,\"points\":[],\"notice\":\"Artefact non monté dans cet environnement.\"}"
        );
    }

    @GetMapping(value = "/benchmark", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> getBenchmarkStats() {
        return readArtifactOrFallback(
                List.of("stat_validation.json", "benchmark/summary_cv.json"),
                "{\"notice\":\"Artefact stat_validation.json non monté dans cet environnement.\"}"
        );
    }

    @GetMapping(value = "/shap-global", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> getShapGlobal() {
        return readArtifactOrFallback(
                List.of("explainability/shap_global.json"),
                "{\"notice\":\"Artefact shap_global.json non monté dans cet environnement.\"}"
        );
    }

    @GetMapping(value = "/uncertainty", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> getUncertaintyMetrics() {
        return readArtifactOrFallback(
                List.of("uncertainty/uncertainty.json", "champion/uncertainty.json"),
                "{\"notice\":\"Artefact uncertainty.json non monté dans cet environnement.\"}"
        );
    }

    private ResponseEntity<String> readArtifactOrFallback(List<String> relativeCandidates, String fallbackJson) {
        List<Path> baseCandidates = List.of(
                artifactsBaseDir,
                Paths.get("ml-research/artifacts"),
                Paths.get("../ml-research/artifacts"),
                Paths.get("../../ml-research/artifacts")
        );

        for (Path base : baseCandidates) {
            for (String rel : relativeCandidates) {
                Path target = base.resolve(rel).normalize();
                if (Files.isRegularFile(target)) {
                    try {
                        String content = Files.readString(target, StandardCharsets.UTF_8);
                        return ResponseEntity.ok()
                                .contentType(MediaType.APPLICATION_JSON)
                                .body(content);
                    } catch (IOException ignored) {
                        // Passe au candidat suivant
                    }
                }
            }
        }
        return ResponseEntity.status(HttpStatus.OK)
                .contentType(MediaType.APPLICATION_JSON)
                .body(fallbackJson);
    }
}
