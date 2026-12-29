const presentations = {
  HIGH_RISK: {
    label: "SUSPICIOUS — HIGH RISK",
    icon: "!",
    className: "risk-red",
    explanation: "The backend flagged multiple high-confidence inconsistencies for review. This is not an authenticity verdict.",
  },
  NEEDS_REVIEW: {
    label: "NEEDS REVIEW",
    icon: "!",
    className: "risk-amber",
    explanation: "The available evidence is inconclusive. Review the card details and supporting evidence.",
  },
  REFERENCE_CONSISTENT: {
    label: "REFERENCE CONSISTENT",
    icon: "✓",
    className: "risk-green",
    explanation: "Available references are consistent with the submitted details. This does not establish authenticity.",
  },
  RECAPTURE_REQUIRED: {
    label: "RECAPTURE REQUIRED",
    icon: "↻",
    className: "risk-blue",
    explanation: "Image quality is insufficient for a useful risk assessment. Retake the requested images.",
  },
  NOT_ASSESSED: {
    label: "NOT ASSESSED",
    icon: "—",
    className: "risk-neutral",
    explanation: "A Card Risk Assessment has not been recorded for this inspection.",
  },
};

const knownStatuses = new Set([
  "HIGH_RISK", "NEEDS_REVIEW", "REFERENCE_CONSISTENT", "RECAPTURE_REQUIRED",
]);

function isRiskStatus(value) {
  return typeof value === "string" && knownStatuses.has(value);
}

function hasLegacyRecaptureEvidence(inspection) {
  if (inspection?.status === "needs_capture_review") return true;
  const quality = inspection?.quality_report || {};
  return [quality.front, quality.back].some((side) =>
    side?.capture_quality === "retake_recommended" || side?.card_cropped === true
      || (Array.isArray(side?.warnings) && side.warnings.length > 0),
  );
}

export function getRiskPresentation(inspection) {
  const assessment = inspection?.quality_report?.risk_assessment;
  const qualityStatus = typeof assessment?.image_quality?.status === "string"
    ? assessment.image_quality.status.toUpperCase()
    : undefined;
  const backendStatus = typeof assessment?.status === "string"
    ? assessment.status.toUpperCase()
    : undefined;
  const storedRiskLevel = typeof inspection?.risk_level === "string"
    ? inspection.risk_level.toUpperCase()
    : undefined;

  // Capture failure always takes precedence over an authenticity classification.
  const status = backendStatus === "RECAPTURE_REQUIRED"
    || qualityStatus === "RECAPTURE_REQUIRED"
    || ((!assessment || !assessment.image_quality) && hasLegacyRecaptureEvidence(inspection))
    ? "RECAPTURE_REQUIRED"
    : isRiskStatus(backendStatus)
      ? backendStatus
      : isRiskStatus(storedRiskLevel)
        ? storedRiskLevel
        : "NOT_ASSESSED";

  const presentation = presentations[status];
  const storedScore = typeof inspection?.risk_score === "number" ? inspection.risk_score : null;
  const assessmentScore = typeof assessment?.risk_score === "number" ? assessment.risk_score : storedScore;
  return {
    ...presentation,
    status,
    assessment,
    quality: assessment?.image_quality || inspection?.quality_report?.image_quality || null,
    marketplace: assessment?.marketplace_findings || null,
    evidence: Array.isArray(assessment?.evidence) ? assessment.evidence : [],
    inconsistencies: Array.isArray(assessment?.inconsistencies) ? assessment.inconsistencies : [],
    riskScore: status === "NOT_ASSESSED" || status === "RECAPTURE_REQUIRED" ? null : assessmentScore,
    explanation: typeof assessment?.explanation === "string" && assessment.explanation.trim()
      ? assessment.explanation
      : presentation.explanation,
  };
}
