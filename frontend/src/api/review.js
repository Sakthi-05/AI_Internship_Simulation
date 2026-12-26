// Allow the 215s agent deadline plus persistence and transport time.
const REVIEW_TIMEOUT_MS = 245_000;
export async function reviewVersion(client, projectId, versionId) {
  const path = `/api/projects/${projectId}/reviews/versions/${versionId}`;
  let review;
  try {
    ({ data: review } = await client.post(path, undefined, { timeout: REVIEW_TIMEOUT_MS }));
  } catch (error) {
    // A lost response does not mean the transaction failed. Read the same
    // version before deciding what to do. Never replay the upload.
    if (error.status || error.code === "ERR_CANCELED") throw error;
    ({ data: review } = await client.get(path));
    if (review.status === "not_started") throw error;
  }

  // Another tab may already own the review. Wait for its persisted decision.
  const deadline = Date.now() + REVIEW_TIMEOUT_MS;
  while (review.status === "in_progress" && Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 3000));
    ({ data: review } = await client.get(path));
  }
  if (review.status === "failed") {
    throw new Error(review.error || "Review interrupted. Your work is saved.");
  }
  if (review.status === "completed" && review.raw?.evaluation_source !== "insufficient_evidence"
      && ["approved", "changes_required", "rejected"].includes(review.result)) {
    await client.post(path + "/manager-review", undefined, { timeout: 105_000 });
  }
}
