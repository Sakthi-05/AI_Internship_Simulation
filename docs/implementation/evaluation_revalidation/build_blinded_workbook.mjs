import fs from "node:fs/promises";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";
import { fileURLToPath } from "node:url";

const input = new URL("./benchmark_blinded_40.json", import.meta.url);
const output = new URL("./outputs/review/blinded_grading.xlsx", import.meta.url);
try {
  await fs.access(output);
  throw new Error("Refusing to overwrite an existing grading workbook");
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}
const data = JSON.parse(await fs.readFile(input, "utf8"));
const wb = Workbook.create();
const instructions = wb.worksheets.add("Instructions");
const review = wb.worksheets.add("Review");
const cases = wb.worksheets.add("Cases");
for (const sh of [instructions, review, cases]) sh.showGridLines = false;

const notes = [
  ["Blinded internship benchmark grading"],
  ["Save separate copies for Reviewer A, Reviewer B and the adjudicator. Never share either review before both reviewers lock their copies."],
  ["Use the Cases sheet to read the complete task, criteria and submitted file contents. The file paths shown are archive paths, not links to local files."],
  ["In Review, enter a consistent pseudonym, an outcome and a separate holistic score where appropriate. Complete both criterion fields and mark LOCKED only after finishing the review."],
  ["Credit: 100 fully satisfied; 75 substantial with a minor gap; 50 meaningful partial work; 25 limited supported work; 0 demonstrably unmet; INSUFFICIENT means no justified score."],
  ["For each positive credit give a submitted path, verbatim excerpt and explanation. For less than 100 explain what is missing. Do not infer runtime execution from static evidence."],
  ["The equal-weight score is calculated only when both criterion credits are numeric. Unrelated and superficial submissions remain unscored; do not enter a holistic score for them."],
  ["For unrelated or superficial work leave both credits blank and explain that decision in Mandatory justification. If a criterion is INSUFFICIENT, choose INSUFFICIENT_EVIDENCE as the outcome and leave the holistic score blank; the importer records the exclusion."],
  ["After A and B lock, provide their saved copies and a separately completed adjudicator copy to the import tool. The adjudicator explains disagreements in the final column."],
  ["Frozen benchmark: revalidation-blinded-1. Calibration cases and held-out candidates are labelled; review conceptual overlap before locking held-out cases."],
];
instructions.getRange(`A1:A${notes.length}`).values = notes;
instructions.getRange("A1").format.font = { name: "Arial", bold: true, size: 16, color: "#17324d" };
instructions.getRange("A2:A10").format.font = { name: "Arial", size: 11, color: "#1a2835" };
instructions.getRange("A1:A10").format.columnWidth = 115;
instructions.getRange("A2:A10").format.wrapText = true;
instructions.getRange("A2:A10").format.rowHeight = 42;

const caseHeaders = ["Case ID", "Partition", "Role", "Difficulty", "Format", "Task", "Context and deliverable", "Mandatory criterion", "Improvement criterion", "Submitted files and contents", "Prior submission (revision cases)"];
cases.getRange("A1:K1").values = [caseHeaders];
const rows = data.cases.map(c => [c.case_id, c.partition, c.role, c.difficulty, c.format, c.specification.title,
  `${c.specification.context}\n${c.specification.deliverable}\n${c.specification.constraints.join("\n")}`,
  c.specification.criteria[0].description, c.specification.criteria[1].description,
  Object.entries(c.evidence).map(([p, text]) => `--- ${p} ---\n${text}`).join("\n\n"),
  c.previous_evidence ? Object.entries(c.previous_evidence).map(([p, text]) => `--- ${p} ---\n${text}`).join("\n\n") : "None"]);
cases.getRange(`A2:K${rows.length + 1}`).values = rows;
cases.freezePanes.freezeRows(1);
cases.getRange(`A1:K${rows.length + 1}`).format.font = { name: "Arial", size: 10 };
cases.getRange(`F2:K${rows.length + 1}`).format.wrapText = true;
rows.forEach((row, index) => {
  const lines = Math.max(...[row[6], row[7], row[8], row[9], row[10]].map(value =>
    String(value).split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 60)), 0)));
  cases.getRange(`A${index + 2}:K${index + 2}`).format.rowHeight = Math.min(350, Math.max(90, lines * 15));
});
for (const [col, width] of Object.entries({ A: 18, B: 22, C: 24, D: 15, E: 12, F: 30, G: 42, H: 46, I: 46, J: 70, K: 45 })) cases.getRange(`${col}:${col}`).format.columnWidth = width;

const headers = ["Case ID", "Partition", "Role", "Difficulty", "Task", "Mandatory criterion", "Improvement criterion", "Reviewer pseudonym", "Reference outcome", "Holistic reference score", "Lock status", "Mandatory credit", "Mandatory evidence path", "Mandatory verbatim excerpt", "Mandatory justification", "Mandatory missing", "Improvement credit", "Improvement evidence path", "Improvement verbatim excerpt", "Improvement justification", "Improvement missing", "Equal-weight score", "Disagreement / adjudication rationale"];
review.getRange("A1:W1").values = [headers];
review.getRange(`A2:G${data.cases.length + 1}`).values = data.cases.map(c => [c.case_id, c.partition, c.role, c.difficulty, c.specification.title, c.specification.criteria[0].description, c.specification.criteria[1].description]);
for (let row = 2; row <= data.cases.length + 1; row++) {
  review.getRange(`V${row}`).formulas = [[`=IF(OR(I${row}="",I${row}="UNRELATED",I${row}="SUPERFICIAL",I${row}="INSUFFICIENT_EVIDENCE",L${row}="",Q${row}="",L${row}="INSUFFICIENT",Q${row}="INSUFFICIENT"),"",ROUND((L${row}+Q${row})/2,0))`]];
}
review.getRange(`I2:I${rows.length + 1}`).dataValidation = { rule: { type: "list", values: ["APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED", "UNRELATED", "SUPERFICIAL", "INSUFFICIENT_EVIDENCE"] } };
review.getRange(`K2:K${rows.length + 1}`).dataValidation = { rule: { type: "list", values: ["LOCKED"] } };
for (const col of ["L", "Q"]) review.getRange(`${col}2:${col}${rows.length + 1}`).dataValidation = { rule: { type: "list", values: ["0", "25", "50", "75", "100", "INSUFFICIENT"] } };
review.getRange(`A1:W${rows.length + 1}`).format.font = { name: "Arial", size: 10 };
review.getRange(`H2:U${rows.length + 1}`).format.fill = "#fff4d6";
review.getRange(`W2:W${rows.length + 1}`).format.fill = "#fff4d6";
review.getRange(`A2:W${rows.length + 1}`).format.rowHeight = 75;
review.getRange(`E2:W${rows.length + 1}`).format.wrapText = true;
for (const col of "ABCDEFGHIJKLMNOPQRSTUVWXYZ".slice(0, 23)) review.getRange(`${col}:${col}`).format.columnWidth = ({A:18,B:22,C:24,D:15,E:28,F:45,G:45,H:22,I:25,J:20,K:16,L:18,M:26,N:48,O:42,P:38,Q:18,R:26,S:48,T:42,U:38,V:18,W:45})[col];
review.freezePanes.freezeRows(1);
review.freezePanes.freezeColumns(1);
for (const sh of [review, cases]) sh.getRange(`A1:${sh === review ? "W" : "K"}1`).format = { fill: "#17324d", font: { name: "Arial", size: 10, bold: true, color: "#ffffff" }, wrapText: true, rowHeight: 38 };
review.getRange("I2").values = [["CHANGES_REQUESTED"]];
review.getRange("L2").values = [["0"]];
review.getRange("Q2").values = [["75"]];
wb.recalculate();
console.log("Formula boundary check", JSON.stringify((await wb.inspect({kind:"table", range:"Review!I2:V2", include:"values,formulas", tableMaxRows:1, tableMaxCols:14})).ndjson));
review.getRange("I2").clear({applyTo:"contents"});
review.getRange("L2").clear({applyTo:"contents"});
review.getRange("Q2").clear({applyTo:"contents"});
wb.recalculate();
for (const [name, range] of [["Instructions", "A1:A10"], ["Review", "A1:G5"], ["Cases", "A1:F5"]]) {
  const preview = await wb.render({ sheetName: name, range, scale: 1, format: "png" });
  await fs.writeFile(new URL(`./outputs/review/preview_${name}.png`, import.meta.url), new Uint8Array(await preview.arrayBuffer()));
}
const exported = await SpreadsheetFile.exportXlsx(wb);
await exported.save(fileURLToPath(output));
console.log(`Created ${data.cases.length} blinded cases`);
