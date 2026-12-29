export type RiskStatus =
  | "HIGH_RISK"
  | "NEEDS_REVIEW"
  | "REFERENCE_CONSISTENT"
  | "RECAPTURE_REQUIRED"
  | "NOT_ASSESSED";

export function getRiskPresentation(inspection: any): {
  status: RiskStatus;
  label: string;
  icon: string;
  className: string;
  explanation: string;
  assessment: any;
  quality: any;
  marketplace: any;
  evidence: any[];
  inconsistencies: any[];
  riskScore: number | null;
};
