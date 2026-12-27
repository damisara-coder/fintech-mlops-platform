// Trois transactions RÉELLES du lot de test de P2 (champion/demo_transactions.json), une par scénario du simulateur.
// Source : ml-research/artifacts/champion/demo_transactions.json (ADR-003 : le simulateur envoie ces 29 features au modèle).
// Les champs « expected » sont les sorties attendues du modèle, utilisées par le faux backend.

export type DemoScenario = "normal" | "fraud" | "uncertain";

export interface DemoTransaction {
  scenario: DemoScenario;
  features: Record<string, number>;
  expected: { probability: number; uncertainty_score: number; is_uncertain: boolean; interval: [number, number]; decision: "APPROVED" | "BLOCKED" | "HUMAN_REVIEW" };
}

export const DEMO_TRANSACTIONS: Record<DemoScenario, DemoTransaction> = {
  normal: {
    scenario: "normal",
    features: {"V1": 1.418817, "V2": -0.507078, "V3": -0.250864, "V4": -0.958281, "V5": -0.342701, "V6": -0.134629, "V7": -0.40021, "V8": -0.091743, "V9": -1.175165, "V10": 0.85148, "V11": 0.217223, "V12": 0.334392, "V13": 0.800482, "V14": 0.206469, "V15": 0.190337, "V16": -0.810113, "V17": -0.711926, "V18": 1.703803, "V19": -0.036072, "V20": -0.376027, "V21": -0.399714, "V22": -0.706034, "V23": -0.127956, "V24": -0.784161, "V25": 0.409326, "V26": 1.092288, "V27": -0.071068, "V28": -0.014066, "Amount": 21.6},
    expected: { probability: 1.1e-05, uncertainty_score: 0.0, is_uncertain: false, interval: [0.0, 0.000669], decision: "APPROVED" },
  },
  fraud: {
    scenario: "fraud",
    features: {"V1": -1.512516, "V2": 1.133139, "V3": -1.601052, "V4": 2.813401, "V5": -2.664503, "V6": -0.310371, "V7": -1.520895, "V8": 0.852996, "V9": -1.496495, "V10": -4.056293, "V11": 1.553756, "V12": -2.743551, "V13": 1.504541, "V14": -5.428788, "V15": -0.016017, "V16": -3.727188, "V17": -3.9463, "V18": -1.680286, "V19": 2.303613, "V20": 1.249586, "V21": 0.729828, "V22": 0.485286, "V23": 0.567005, "V24": 0.323586, "V25": 0.040871, "V26": 0.825814, "V27": 0.414482, "V28": 0.267265, "Amount": 318.11},
    expected: { probability: 0.992548, uncertainty_score: 0.2595, is_uncertain: false, interval: [0.670621, 0.992548], decision: "BLOCKED" },
  },
  uncertain: {
    scenario: "uncertain",
    features: {"V1": 2.016862, "V2": 2.734248, "V3": -4.916562, "V4": 4.8097, "V5": 3.321098, "V6": -1.602855, "V7": 1.347216, "V8": -0.567009, "V9": -0.707695, "V10": -2.192541, "V11": 1.621603, "V12": -4.280233, "V13": 2.273493, "V14": -6.44011, "V15": -0.643098, "V16": 3.358763, "V17": 6.029339, "V18": 3.505916, "V19": -2.575181, "V20": -0.017327, "V21": -0.521871, "V22": -1.108517, "V23": -0.251791, "V24": -1.758775, "V25": 0.527911, "V26": 0.167978, "V27": -0.00632, "V28": 0.100823, "Amount": 0.77},
    expected: { probability: 0.228346, uncertainty_score: 0.997, is_uncertain: true, interval: [0.228346, 0.830088], decision: "HUMAN_REVIEW" },
  },
};
