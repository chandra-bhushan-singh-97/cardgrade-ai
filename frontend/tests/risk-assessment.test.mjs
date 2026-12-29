import assert from "node:assert/strict";
import test from "node:test";
import { getRiskPresentation } from "../app/risk-assessment.mjs";

const inspection = (status, extra = {}) => ({
  risk_level: status,
  quality_report: { risk_assessment: { status, explanation: `Backend explanation for ${status}.`, ...extra } },
});

test("renders backend HIGH_RISK as suspicious red status", () => {
  const view = getRiskPresentation(inspection("HIGH_RISK"));
  assert.equal(view.label, "SUSPICIOUS — HIGH RISK");
  assert.equal(view.className, "risk-red");
  assert.equal(view.explanation, "Backend explanation for HIGH_RISK.");
});

test("renders NEEDS_REVIEW as amber status", () => {
  const view = getRiskPresentation(inspection("NEEDS_REVIEW"));
  assert.equal(view.label, "NEEDS REVIEW");
  assert.equal(view.className, "risk-amber");
});

test("renders REFERENCE_CONSISTENT as green status", () => {
  const view = getRiskPresentation(inspection("REFERENCE_CONSISTENT"));
  assert.equal(view.label, "REFERENCE CONSISTENT");
  assert.equal(view.className, "risk-green");
});

test("renders RECAPTURE_REQUIRED as blue and lets quality failure take precedence", () => {
  const view = getRiskPresentation(inspection("HIGH_RISK", {
    image_quality: { status: "RECAPTURE_REQUIRED" },
  }));
  assert.equal(view.status, "RECAPTURE_REQUIRED");
  assert.equal(view.label, "RECAPTURE REQUIRED");
  assert.equal(view.className, "risk-blue");
});

test("renders an explicit backend RECAPTURE_REQUIRED status", () => {
  const view = getRiskPresentation(inspection("RECAPTURE_REQUIRED"));
  assert.equal(view.status, "RECAPTURE_REQUIRED");
  assert.equal(view.className, "risk-blue");
});

test("renders missing or unknown assessment as NOT ASSESSED without a score", () => {
  const missing = getRiskPresentation({ risk_level: "not_assessed", risk_score: 44, quality_report: {} });
  const unknown = getRiskPresentation(inspection("some-old-value"));
  assert.equal(missing.label, "NOT ASSESSED");
  assert.equal(missing.riskScore, null);
  assert.equal(unknown.status, "NOT_ASSESSED");
});

test("uses a recognized stored backend risk_level when older reports lack nested assessment JSON", () => {
  const view = getRiskPresentation({ risk_level: "REFERENCE_CONSISTENT", risk_score: null, quality_report: {} });
  assert.equal(view.status, "REFERENCE_CONSISTENT");
  assert.equal(view.className, "risk-green");
});

test("never displays a risk score for RECAPTURE_REQUIRED", () => {
  const view = getRiskPresentation({
    risk_level: "RECAPTURE_REQUIRED",
    risk_score: 99,
    quality_report: { risk_assessment: { status: "RECAPTURE_REQUIRED", risk_score: 99 } },
  });
  assert.equal(view.riskScore, null);
});

test("legacy recapture evidence is not rendered as a risk classification", () => {
  const view = getRiskPresentation({
    risk_level: "inconclusive",
    status: "needs_capture_review",
    quality_report: { front: { warnings: ["Image may be blurry"] } },
  });
  assert.equal(view.status, "RECAPTURE_REQUIRED");
});
