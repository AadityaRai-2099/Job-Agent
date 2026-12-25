import { useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BriefcaseBusiness, LayoutDashboard, Search, ClipboardList, FileText,
  CircleHelp, LogOut, MapPin, ExternalLink, Upload, Download,
  Send, ChevronDown, Bell,
} from "lucide-react";
import type { Job, User } from "@/lib/api-contract";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";

type Props = { user: User };
type Page = "dashboard" | "jobs" | "applications" | "resumes" | "contact";

export function Workspace({ user }: Props) {
  const [page, setPage] = useState<Page>("dashboard");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const queryClient = useQueryClient();
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: () => queryClient.clear(),
  });

  return (
    <div className={`waypoint-shell${sidebarOpen ? "" : " sidebar-hidden"}`}>
      <aside className="waypoint-sidebar">
        <div className="waypoint-logo"><BrandMark /><span>Waypoint</span></div>
        <nav className="waypoint-nav" aria-label="Primary navigation">
          <NavItem active={page === "dashboard"} icon={<LayoutDashboard />} label="Dashboard" onClick={() => setPage("dashboard")} />
          <NavItem active={page === "jobs"} icon={<Search />} label="Find jobs" onClick={() => setPage("jobs")} />
          <NavItem active={page === "applications"} icon={<ClipboardList />} label="Applications" onClick={() => setPage("applications")} />
          <NavItem active={page === "resumes"} icon={<FileText />} label="Resumes" onClick={() => setPage("resumes")} />
          <NavItem active={page === "contact"} icon={<CircleHelp />} label="Contact" onClick={() => setPage("contact")} />
        </nav>
        <div className="workspace-support">
          <span>SUPPORT</span>
          <button onClick={() => setPage("contact")}>Contact the developer</button>
        </div>
        <div className="waypoint-user">
          <div className="waypoint-avatar">{user.username.slice(0, 1).toUpperCase()}</div>
          <div><strong>{user.username}</strong><span>Personal workspace</span></div>
          <button aria-label="Sign out" onClick={() => logout.mutate()} title="Sign out">
            <LogOut size={15} />
          </button>
        </div>
      </aside>

      <div className="waypoint-main">
        <header className="waypoint-topbar">
          <div className="mobile-waypoint"><BrandMark /><span>Waypoint</span></div>
          <nav className="top-workspace-nav">
            <span>Workspace</span><span className="top-divider" />
            <strong>{pageTitle(page)}</strong>
          </nav>
          <div className="top-actions">
            <button aria-label="Notifications" className="top-icon"><Bell size={16} /></button>
            <button
              className="top-profile"
              aria-label={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
              aria-expanded={sidebarOpen}
              title={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
              onClick={() => setSidebarOpen((open) => !open)}
            >
              {user.username.slice(0, 1).toUpperCase()} <ChevronDown size={14} />
            </button>
          </div>
        </header>

        <main className="waypoint-content">
          {page === "dashboard" && <Dashboard onNavigate={setPage} />}
          {page === "jobs" && <JobsPage />}
          {page === "applications" && <ApplicationsPage />}
          {page === "resumes" && <ResumesPage />}
          {page === "contact" && <ContactPage />}
        </main>
      </div>
    </div>
  );
}

function Dashboard({ onNavigate }: { onNavigate: (page: Page) => void }) {
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const profiles = useQuery({ queryKey: ["search-profiles"], queryFn: api.searchProfiles });
  const items = jobs.data?.items ?? [];

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE" title="Dashboard" />
      <section className="dashboard-grid">
        <div className="upload-card">
          <div className="upload-drop" onDragOver={(event) => event.preventDefault()}>
            <span className="upload-icon"><Upload size={20} /></span>
            <strong>Upload your résumé</strong>
            <p>PDF, up to 5 MB</p>
            <ResumeUploader />
          </div>
          {profiles.data?.[0] && (
            <div className="matched-profile">
              <span className="status-dot" />
              <div><strong>Matching with Alex_Morgan_Resume.pdf</strong><p>Use your latest résumé to get more relevant job matches.</p></div>
            </div>
          )}
        </div>

        <div className="dashboard-right">
          <div className="section-heading"><div><strong>Recommended jobs</strong><span>{items.length} matches</span></div><button onClick={() => onNavigate("jobs")}>Browse jobs</button></div>
          <div className="recommended-list">
            {(items.length ? items.slice(0, 4) : fallbackJobs).map((job, index) => (
              <JobRow key={job.title + index} job={job} />
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

function JobsPage() {
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const [query, setQuery] = useState("");
  const [bestMatch, setBestMatch] = useState(true);
  const source = jobs.data?.items?.length ? jobs.data.items : fallbackJobs;
  const filtered = source.filter((job) =>
    `${job.title} ${job.company ?? ""} ${job.location ?? ""}`.toLowerCase().includes(query.toLowerCase()),
  );

  return (
    <div className="page-stack">
      <PageHeading eyebrow="JOB DISCOVERY" title="Find jobs" description="Browse roles matched to your resume, skills, and experience." />
      <section className="job-toolbar">
        <label className="search-field"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search job titles or companies" /></label>
        <label className="toolbar-select"><MapPin size={15} /><input placeholder="Location" /></label>
        <select aria-label="Job type"><option>Job type</option><option>Full-time</option><option>Remote</option></select>
        <button className="sort-button" onClick={() => setBestMatch((value) => !value)}>{bestMatch ? "Best match" : "Newest"} <ChevronDown size={14} /></button>
      </section>
      <div className="job-list">
        {(filtered.length ? filtered : source).map((job, index) => (
          <article className="job-card" key={job.title + index}>
            <div className="job-card-main">
              <div className="company-mark">{(job.company ?? "C").slice(0, 1)}</div>
              <div><h2>{job.title}</h2><p>{job.company ?? "Company"} <span>·</span> {job.location ?? "Remote"} <span>·</span> {job.work_mode ?? "Full-time"}</p></div>
            </div>
            <div className="job-card-end">
              <strong>{job.salary_monthly_max ? `${job.salary_currency ?? "INR"} ${Math.round(job.salary_monthly_max).toLocaleString()}` : "Salary not listed"}</strong>
              <div><span>{96 - index}% match</span><a href={job.job_url} target="_blank" rel="noreferrer">View job <ExternalLink size={13} /></a></div>
            </div>
          </article>
        ))}
      </div>
      <div className="pagination"><span>Showing 1–5 of {source.length} jobs</span><button>Next page</button></div>
    </div>
  );
}

function ApplicationsPage() {
  const [filter, setFilter] = useState("All");
  const applications = [
    ["Senior Product Designer", "Linear", "Dec 21, 2026", "Interview", "Dec 23, 2026"],
    ["Product Designer, Growth", "Notion", "Dec 18, 2026", "In review", "Dec 20, 2026"],
    ["Design Systems Designer", "Figma", "Dec 16, 2026", "In review", "Dec 18, 2026"],
    ["Product Designer, Platform", "Webflow", "Dec 14, 2026", "Applied", "Dec 14, 2026"],
  ];
  const visible = filter === "All" ? applications : applications.filter((item) => item[3] === filter);
  return (
    <div className="page-stack">
      <PageHeading eyebrow="APPLICATION TRACKER" title="Applications" description="See where each application stands and what changed recently." />
      <div className="metric-grid">
        <Metric value="6" label="Total applications" />
        <Metric value="2" label="In review" />
        <Metric value="1" label="Interview" />
        <Metric value="1" label="Archived" />
      </div>
      <section className="application-section">
        <div className="application-toolbar">
          <div className="filter-tabs">
            {["All", "Applied", "In review", "Interview", "Archived"].map((name) => (
              <button className={filter === name ? "active" : ""} onClick={() => setFilter(name)} key={name}>{name}{name !== "All" && <span>{applications.filter((item) => item[3] === name).length}</span>}</button>
            ))}
          </div>
          <button className="sort-button">Newest first <ChevronDown size={14} /></button>
        </div>
        <div className="application-table">
          <div className="application-header"><span>Role / Company</span><span>Date applied</span><span>Status</span><span>Last updated</span></div>
          {visible.map((row) => (
            <div className="application-row" key={row[0]}>
              <div><strong>{row[0]}</strong><span>{row[1]}</span></div>
              <span>{row[2]}</span>
              <span><b className={`status status-${row[3].toLowerCase().replace(" ", "-")}`}>{row[3]}</b></span>
              <span>{row[4]}</span>
            </div>
          ))}
          {visible.length === 0 && <div className="application-empty">No applications in this stage.</div>}
        </div>
      </section>
    </div>
  );
}

function ResumesPage() {
  const [primary, setPrimary] = useState("Alex_Morgan_Resume.pdf");
  return (
    <div className="page-stack">
      <PageHeading eyebrow="DOCUMENT LIBRARY" title="Resumes" description="Manage the files you use to match with jobs and apply." />
      <section className="resume-grid">
        <div className="resume-panel">
          <div className="resume-count"><strong>Uploaded résumés</strong><span>2 files</span></div>
          {[
            ["Alex_Morgan_Resume.pdf", "PDF · 248 KB · Uploaded Dec 15, 2026"],
            ["Alex_Morgan_Product_Design.docx", "DOCX · 96 KB · Uploaded Dec 2, 2026"],
          ].map(([name, details]) => (
            <article className="resume-file" key={name}>
              <span className="file-icon"><FileText size={18} /></span>
              <div><strong>{name}</strong><p>{details}</p></div>
              {primary === name ? <b className="primary-badge">Primary résumé</b> : <button onClick={() => setPrimary(name)}>Set as primary</button>}
              <button aria-label={`Download ${name}`}><Download size={15} /></button>
            </article>
          ))}
        </div>
        <div className="resume-panel resume-upload">
          <strong>Add another résumé</strong>
          <div className="resume-drop">
            <Upload size={20} />
            <p>Select the résumé type, then choose a PDF to upload.</p>
            <span>PDF, up to 5 MB</span>
            <ResumeUploader />
          </div>
          <p className="privacy-note">Your résumés are private. Waypoint does not send them to employers on your behalf.</p>
        </div>
      </section>
    </div>
  );
}

function ResumeUploader() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [trackTag, setTrackTag] = useState("");
  const tracks = useQuery({ queryKey: ["tracks"], queryFn: api.tracks });
  const upload = useMutation({
    mutationFn: ({ file, tag }: { file: File; tag: string }) => api.uploadResume(file, tag),
  });

  function chooseFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (file && trackTag) upload.mutate({ file, tag: trackTag });
    event.target.value = "";
  }

  return (
    <div className="resume-uploader">
      <label className="resume-track-picker">
        Résumé type
        <select
          value={trackTag}
          onChange={(event) => setTrackTag(event.target.value)}
          disabled={tracks.isPending || tracks.isError || upload.isPending}
        >
          <option value="">Select a type</option>
          {tracks.data?.map((track) => (
            <option key={track.slug} value={track.slug}>{track.label}</option>
          ))}
        </select>
      </label>
      <input
        ref={inputRef}
        className="resume-file-input"
        type="file"
        accept=".pdf,application/pdf"
        aria-label="Choose a PDF résumé"
        tabIndex={-1}
        onChange={chooseFile}
      />
      <button
        type="button"
        className="resume-browse-button"
        onClick={() => inputRef.current?.click()}
        disabled={!trackTag || tracks.isPending || tracks.isError || upload.isPending}
      >
        {upload.isPending ? "Uploading…" : "Browse files"}
      </button>
      <p className="resume-upload-feedback" role="status" aria-live="polite">
        {tracks.isError
          ? `Could not load résumé types: ${tracks.error.message}`
          : upload.isError
            ? `Upload failed: ${upload.error.message}`
            : upload.isSuccess
              ? "Upload complete. Your résumé was added as a draft."
              : !trackTag && !tracks.isPending
                ? "Choose a résumé type to continue."
                : ""}
      </p>
    </div>
  );
}

function ContactPage() {
  const [sent, setSent] = useState(false);
  function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setSent(true); }
  return (
    <div className="page-stack">
      <PageHeading eyebrow="SUPPORT & FEEDBACK" title="Contact" description="Get help with Waypoint, report an issue, or suggest an improvement." />
      <section className="contact-layout">
        <aside className="support-card">
          <strong>Developer support</strong>
          <p>Use this form for account access, résumé uploads, job listings, or general feedback.</p>
          <span>Typical reply</span><b>Within 1–2 business days</b>
        </aside>
        <form className="contact-form" onSubmit={submit}>
          <div className="form-two"><label>Name<input placeholder="Alex Morgan" required /></label><label>Email address<input type="email" placeholder="alex@example.com" required /></label></div>
          <label>Topic<select><option>Help resolving a bug</option><option>Account access</option><option>Feature suggestion</option><option>General feedback</option></select></label>
          <label>Subject<input placeholder="A short summary" required /></label>
          <label>Message<textarea placeholder="Tell me what happened or what you'd like to see…" required /></label>
          {sent && <p className="sent-note">Your message is ready for the support team.</p>}
          <div className="privacy-row"><span>Protect your information</span><p>Please don’t include passwords, résumé files, or other sensitive information in your message.</p></div>
          <button className="send-button" type="submit">Send message <Send size={15} /></button>
        </form>
      </section>
    </div>
  );
}

function PageHeading({ eyebrow, title, description }: { eyebrow: string; title: string; description?: string }) {
  return <div className="page-heading"><span>{eyebrow}</span><h1>{title}</h1>{description && <p>{description}</p>}</div>;
}

function Metric({ value, label }: { value: string; label: string }) {
  return <div className="metric"><strong>{value}</strong><span>{label}</span></div>;
}

function JobRow({ job }: { job: Job }) {
  return (
    <a className="recommendation" href={job.job_url} target="_blank" rel="noreferrer">
      <span className="company-mark small">{(job.company ?? "C").slice(0, 1)}</span>
      <div><strong>{job.title}</strong><span>{job.company ?? "Company"} <b>·</b> {job.location ?? "Remote"}</span></div>
      <div className="recommendation-end"><strong>{job.salary_monthly_max ? `${job.salary_currency ?? "INR"} ${Math.round(job.salary_monthly_max).toLocaleString()}` : "Salary not listed"}</strong><span>{formatDate(job.date_posted)}</span></div>
    </a>
  );
}

function NavItem({ active, icon, label, onClick }: { active: boolean; icon: React.ReactNode; label: string; onClick: () => void }) {
  return <button className={active ? "active" : ""} onClick={onClick}>{icon}<span>{label}</span></button>;
}

function BrandMark() {
  return <span className="brand-mark" aria-hidden="true"><BriefcaseBusiness size={15} /></span>;
}

function pageTitle(page: Page) {
  return ({ dashboard: "Dashboard", jobs: "Find jobs", applications: "Applications", resumes: "Resumes", contact: "Contact" })[page];
}

const fallbackJobs: Job[] = [
  { title: "Senior Product Designer", company: "Linear", location: "Remote", work_mode: "Full-time", salary_monthly_max: null, salary_currency: "USD", date_posted: "2026-12-23", job_url: "#" } as Job,
  { title: "Product Designer, Growth", company: "Notion", location: "New York, NY", work_mode: "Hybrid", salary_monthly_max: null, salary_currency: "USD", date_posted: "2026-12-22", job_url: "#" } as Job,
  { title: "Design Systems Designer", company: "Figma", location: "San Francisco, CA", work_mode: "Hybrid", salary_monthly_max: null, salary_currency: "USD", date_posted: "2026-12-21", job_url: "#" } as Job,
  { title: "Product Designer, Platform", company: "Webflow", location: "Remote", work_mode: "Full-time", salary_monthly_max: null, salary_currency: "USD", date_posted: "2026-12-20", job_url: "#" } as Job,
];
