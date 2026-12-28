// The fields of a fact and of a job, project or degree. Used for editing one and for adding one.
import { Field } from "../parts.jsx";
import { capital } from "../words.js";

export function FactFields({ value, onChange, data }) {
  const set = (field) => (event) => onChange({ ...value, [field]: event.target.value });
  return (
    <>
      <Field label="What did you do?">
        <textarea rows="4" value={value.wording} onChange={set("wording")} />
      </Field>
      <div className="grid">
        <Field label="Job or project">
          <select
            value={value.experience_id ?? ""}
            onChange={(event) =>
              onChange({ ...value, experience_id: event.target.value ? Number(event.target.value) : null })
            }
          >
            <option value="">Not linked</option>
            {data.entries.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {entry.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Type">
          <select value={value.category} onChange={set("category")}>
            {data.categories.map((name) => (
              <option key={name} value={name}>
                {capital(name)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Work area" help="The part of the job, such as Pricing">
          <input value={value.work_area} onChange={set("work_area")} />
        </Field>
        <Field label="Skills it shows" help="Separated by commas">
          <input value={value.skills} onChange={set("skills")} />
        </Field>
      </div>
      <Field label="Notes" help="Context for later, such as how you measured it">
        <textarea rows="2" value={value.notes} onChange={set("notes")} />
      </Field>
    </>
  );
}
// In the form, skills are one line of text. The server wants a list.
export const toServer = (value) => ({
  ...value,
  skills: value.skills
    .split(",")
    .map((name) => name.trim())
    .filter(Boolean),
});

export function EntryFields({ value, onChange, kinds }) {
  const input = (field, label) => (
    <Field label={label}>
      <input value={value[field]} onChange={(event) => onChange({ ...value, [field]: event.target.value })} />
    </Field>
  );
  return (
    <div className="grid">
      {input("organisation", "Company, project or college")}
      {input("title", "Job title or degree")}
      {input("start_date", "Start, such as 03/2022")}
      {input("end_date", "End, or Present")}
      {input("location", "Location")}
      <Field label="Type">
        <select value={value.kind} onChange={(event) => onChange({ ...value, kind: event.target.value })}>
          {kinds.map((kind) => (
            <option key={kind} value={kind}>
              {capital(kind)}
            </option>
          ))}
        </select>
      </Field>
    </div>
  );
}
