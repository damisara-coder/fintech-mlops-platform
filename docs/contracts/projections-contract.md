# Contrat « projections » (P2.8) — pour P4 (écran ML Analytics) et P1 (route d'API)

Produit par le Profil 2 (`ml-research/notebooks/P2_8_Projections.ipynb`). Toute modification passe par une PR validée par P2 et P4.

## 1. Fichiers livrés (`ml-research/artifacts/projections/`)

| Fichier | Contenu |
|---|---|
| `projection_pca_2d.json`, `projection_pca_3d.json` | PCA |
| `projection_tsne_2d.json` (+ `projection_tsne_3d.json` si générée) | t-SNE |
| `projection_umap_2d.json`, `projection_umap_3d.json` | UMAP (méthode affichée par défaut sur la maquette 4) |
| `projections_index.json` | liste des fichiers, échantillonnage, mesures de qualité, mises en garde, versions |
| `fig_projections_2d.png`, `fig_umap_3d.png` | figures de référence pour le README |

Chaque fichier fait environ 1 Mo (8 000 points).

## 2. Format (conforme à `GET /api/v1/analytics/umap` de l'OpenAPI)

```json
{
  "method": "UMAP", "dimensions": 2, "total_points": 8000,
  "space": "29 variables d'entrée … standardisées par le prétraitement du champion",
  "sampling": { "…": "voir §4" },
  "parameters": { "n_neighbors": 15, "min_dist": 0.1 },
  "points": [
    { "tx_id": "TX-012345", "x": 1.2345, "y": -3.2101, "label": "uncertain",
      "true_class": 1, "p": 0.1156, "u": 0.99 }
  ]
}
```

En 3D, chaque point a en plus `z`. Champs :

| Champ | Sens |
|---|---|
| `tx_id` | `TX-` + numéro de ligne du jeu de données. **Ce n'est pas un identifiant du flux temps réel** |
| `x`, `y`, `z` | coordonnées |
| `label` | `legitimate` (approuvée par le service), `fraud` (bloquée), `uncertain` (envoyée en revue : incertaine ou zone grise). Ce sont les 3 valeurs de l'OpenAPI |
| `true_class` | vraie classe : 0 légitime, 1 fraude |
| `p` | probabilité de fraude calibrée |
| `u` | `uncertainty_score` (0 à 1 ; `> 0.5` = incertain) |

## 3. Proposition de route (à valider avec P1)

`GET /api/v1/analytics/umap?method=umap|tsne|pca&dimensions=2|3` renvoie le contenu du fichier correspondant (fichiers statiques, aucune dépendance au modèle en ligne). Par défaut : `method=umap&dimensions=2`.

## 4. À respecter à l'affichage

- **Afficher la mention « échantillon enrichi »** sur le graphique : il contient toutes les fraudes et tous les cas envoyés en revue du lot de test, plus des légitimes tirées au hasard. Les proportions affichées ne sont **pas** celles de la production (voir `sampling` : part de fraudes dans l'échantillon et dans la population).
- **Ne pas interpréter les distances, tailles et formes d'amas** de t-SNE et d'UMAP : seule la proximité locale est informative. Le tableau « part de fraudes parmi les voisins » de `projections_index.json` (clé `neighbour_fraud_share`) donne les chiffres vérifiés.
- **Ne pas annoncer** que « la zone d'incertitude se situe entre les amas » : décrire ce que montrent les cartes réelles (le README de P2 le fait avec les chiffres mesurés).
- Couleurs : conserver le sens unique de la charte (vert/bleu = légitime, rouge = fraude, orange = revue).
- Performance : 8 000 points. Utiliser Plotly en **WebGL** (`scattergl` en 2D, `scatter3d` en 3D) ; dessiner d'abord les légitimes, puis les incertains, puis les fraudes pour que les cas rares restent visibles.
- Survol d'un point : afficher `tx_id`, `label`, `p`, `u` et, pour la démo uniquement, `true_class`.
- Ces cartes sont **statiques** (générées une fois par P2). Elles ne sont pas recalculées avec le flux en direct.

## 5. Régénération

Si le modèle champion change (nouvelle version du package), P2 régénère les fichiers : les scores et les statuts d'incertitude en dépendent. P4 ne recalcule rien.
