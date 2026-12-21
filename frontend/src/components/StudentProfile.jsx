import { useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { careerGoalPath, configurationPath, studentPath } from "../lib/onboarding";

const limits = { full_name: 200, college: 200, degree: 150, career_goal: 200 };

function Field({ name, label, optional, required, error, children }) {
  return <div className="onboarding-field">
    <label htmlFor={name}>{label}{optional && <span>Optional</span>}{required && <span>Required</span>}</label>
    {children}
    {error && <p id={name + "-error"} className="onboarding-error" role="alert">{error}</p>}
  </div>;
}

export default function StudentProfile({ profile, configuration, email, onAdvance, onCancel }) {
  const [values, setValues] = useState(() => Object.fromEntries(
    ["full_name", "college", "degree", "year_of_study", "career_goal"].map(name => [name, profile[name] ?? ""]),
  ));
  const [review, setReview] = useState(configuration.career_goal_review);
  const [phase, setPhase] = useState("");
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const pending = useRef(null);
  const form = useRef(null);

  useEffect(() => () => pending.current?.abort(), []);

  function update(event) {
    const { name, value } = event.target;
    setValues(previous => ({ ...previous, [name]: value }));
    setErrors(previous => ({ ...previous, [name]: undefined }));
    if (name === "career_goal") setReview(null);
  }

  function fieldProps(name, help) {
    return {
      id: name, name, value: values[name], onChange: update, maxLength: limits[name],
      "aria-invalid": errors[name] || (name === "career_goal" && review?.status === "rejected") ? true : undefined,
      "aria-describedby": [help, errors[name] && name + "-error"].filter(Boolean).join(" ") || undefined,
    };
  }

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    setError("");
    const local = {};
    if (!values.full_name.trim()) local.full_name = "Enter your full name.";
    if (!values.career_goal.trim()) local.career_goal = "Describe your career goal.";
    setErrors(local);
    const invalid = Object.keys(local)[0];
    if (invalid) {
      form.current.elements.namedItem(invalid)?.focus();
      return;
    }

    const controller = new AbortController();
    pending.current = controller;
    const options = { signal: controller.signal };
    const payload = {
      full_name: values.full_name.trim(), career_goal: values.career_goal.trim(),
      college: values.college.trim() || null, degree: values.degree.trim() || null,
      year_of_study: values.year_of_study === "" ? null : Number(values.year_of_study),
    };
    setPhase("Saving profile...");
    try {
      const { data: saved } = await apiClient.put(studentPath, payload, options);
      setPhase("Validating career goal...");
      const { data: result } = await apiClient.post(careerGoalPath, undefined, { ...options, timeout: 75000 });
      if (result.status === "approved") {
        const { data: current } = await apiClient.get(studentPath, options);
        if (current.career_goal !== saved.career_goal) {
          setReview(null);
          setError("Your saved career goal changed. Review what you entered and validate again.");
          return;
        }
      }
      setReview(result);
      const { data: next } = await apiClient.get(configurationPath, options);
      if (result.status === "approved" && next.goal_approved && next.next_action !== "validate_career_goal") {
        onAdvance(next, saved);
      }
    } catch (failure) {
      if (controller.signal.aborted) return;
      const detail = failure.detail;
      const issues = Array.isArray(detail)
        ? Object.fromEntries(detail.filter(issue => Object.hasOwn(values, issue.loc?.at(-1)))
          .map(issue => [issue.loc.at(-1), issue.msg]))
        : detail?.field && Object.hasOwn(values, detail.field) ? { [detail.field]: failure.message } : {};
      if (Object.keys(issues).length) setErrors(issues);
      else setError(failure.status === 503 && detail?.retryable
        ? "Career goal validation is temporarily unavailable. Please try again."
        : failure.status ? failure.message : "The request could not be completed. Please try again.");
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setPhase("");
    }
  }

  const goalHelp = ["career-example", "career-help", review && "career-review"].filter(Boolean).join(" ");
  const reviewLabel = { approved: "Approved", requires_clarification: "Needs clarification", rejected: "Rejected" };

  return (
    <>
      <div className="onboarding-intro">
        <p className="onboarding-step-label">Step 01 of 04</p>
        <h1>Student profile</h1>
        <p>Tell us about yourself and your career aspirations.</p>
      </div>
      <form ref={form} onSubmit={submit} noValidate>
        <fieldset disabled={Boolean(phase)} aria-label="Student profile fields">
          <section className="onboarding-section" aria-labelledby="personal-heading">
            <h2 id="personal-heading">Personal information</h2>
            <Field name="full_name" label="Full name" required error={errors.full_name}>
              <input {...fieldProps("full_name")} required autoComplete="name" />
            </Field>
            <Field name="email" label="Email address">
              <input id="email" type="email" value={email ?? ""} readOnly autoComplete="email" />
            </Field>
          </section>
          <section className="onboarding-section" aria-labelledby="academic-heading">
            <h2 id="academic-heading">Academic information</h2>
            <Field name="college" label="College" optional error={errors.college}>
              <input {...fieldProps("college")} />
            </Field>
            <div className="onboarding-field-pair">
              <Field name="degree" label="Degree" optional error={errors.degree}>
                <input {...fieldProps("degree")} />
              </Field>
              <Field name="year_of_study" label="Year of study" optional error={errors.year_of_study}>
                <select {...fieldProps("year_of_study")}>
                  <option value="">Select a year</option>
                  {Array.from({ length: 8 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}
                </select>
              </Field>
            </div>
          </section>
          <section className="onboarding-section" aria-labelledby="career-heading">
            <h2 id="career-heading">Career aspirations</h2>
            <Field name="career_goal" label="Career goal" required error={errors.career_goal}>
              <textarea {...fieldProps("career_goal", goalHelp)} required rows={3}
                placeholder="Describe the technical career you would like to pursue." />
            </Field>
            <p id="career-example">For example, I want to become a full-stack developer and build scalable web applications.</p>
            <p id="career-help">Your career goal will be validated before you continue.</p>
            {review && <div id="career-review" className="onboarding-review" data-result={review.status}
              role={review.status === "rejected" ? "alert" : "status"}>
              <strong>{reviewLabel[review.status]}</strong>
              <p>{review.feedback}</p>
              {review.reason && review.reason !== review.feedback && <p>{review.reason}</p>}
            </div>}
          </section>
        </fieldset>
        {error && <p className="onboarding-error" role="alert">{error}</p>}
        <div className={`onboarding-submit-row${onCancel ? " stack-navigation" : ""}`}>
          {onCancel && <button type="button" className="onboarding-secondary" disabled={Boolean(phase)}
            onClick={onCancel}>Back</button>}
          <button className="onboarding-primary" type="submit" disabled={Boolean(phase)}>
            {phase && <span className="onboarding-spinner" aria-hidden="true" />}
            <span aria-live="polite">{phase || "Validate & continue"}</span>
          </button>
        </div>
      </form>
    </>
  );
}
