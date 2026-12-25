import { useEffect, useRef, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BriefcaseBusiness, LayoutDashboard, Search, ClipboardList, FileText,
  CircleHelp, LogOut, MapPin, ExternalLink, Upload,
  Send, ChevronDown, Bell,
} from "lucide-react";
import type { Job, SearchProfileInput, SearchRun, User } from "@/lib/api-contract";
import { ApiError, api } from "@/lib/api";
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
  const queryClient = useQueryClient();
  const jobs = useQuery({ queryKey: ["jobs", "matched"], queryFn: () => api.jobs({ status: "matched", sort: "match" }) });
  const runs = useQuery({
    queryKey: ["search-runs"],
    queryFn: api.runs,
    refetchInterval: (query) => query.state.data?.some((run) => run.status === "running") ? 3000 : false,
  });
  const latestRun = runs.data?.[0];
  const items = jobs.data?.items ?? [];
  const matchNext = useMutation({
    mutationFn: api.matchNextBatch,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["search-runs"] }),
        queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      ]);
    },
  });

  useEffect(() => {
    if (latestRun && latestRun.status !== "running") {
      void queryClient.invalidateQueries({ queryKey: ["jobs"] });
    }
  }, [latestRun?.id, latestRun?.status, latestRun?.finished_at, queryClient]);

  return (
    <div className="page-stack">
      <PageHeading eyebrow="WORKSPACE" title="Dashboard" />
      <section className="dashboard-grid">
        <div className="upload-card">
          <div className="upload-drop" onDragOver={(event) => event.preventDefault()}>
            <span className="upload-icon"><Upload size={20} /></span>
            <strong>Build your job matches</strong>
            <p>Upload a PDF résumé, confirm the parsed version, then choose where to search.</p>
            <ResumeUploader />
          </div>
        </div>

        <div className="dashboard-right">
          <div className="section-heading"><div><strong>Recommended jobs</strong><span>{jobs.data?.total ?? 0} resume matches</span></div><button onClick={() => onNavigate("jobs")}>Browse jobs</button></div>
          <div className="recommended-list">
            {items.slice(0, 4).map((job, index) => (
              <JobRow key={job.title + index} job={job} />
            ))}
            {jobs.isPending && <p className="job-empty">Loading resume matches…</p>}
            {!jobs.isPending && !jobs.isError && items.length === 0 && (
              <p className="job-empty">
                {latestRun?.status === "running"
                  ? "Searching job boards. Your resume matches will appear here."
                  : latestRun?.status === "completed" || latestRun?.status === "partial"
                    ? latestRun.stored_count > 0
                      ? "Jobs were found, but none have a confirmed resume match yet. Check your Gemini setup and run status."
                      : "The search finished without finding eligible jobs. Try broader job titles or another location."
                    : "Upload and confirm a résumé, then start a search to get real job matches."}
              </p>
            )}
            {jobs.isError && <p className="job-empty">Could not load matched jobs: {jobs.error.message}</p>}
          </div>
          {latestRun && remainingMatchCount(latestRun) > 0 && (
            <div className="match-more">
              <span>{remainingMatchCount(latestRun)} more search results are waiting for resume matching.</span>
              <button onClick={() => matchNext.mutate(latestRun.id)} disabled={matchNext.isPending}>
                {matchNext.isPending ? "Matching…" : "Match next batch"}
              </button>
              {matchNext.isError && <p role="alert">Could not match the next batch: {matchNext.error.message}</p>}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function JobsPage() {
  const [sort, setSort] = useState<"match" | "newest">("match");
  const jobs = useQuery({ queryKey: ["jobs", "matched", sort], queryFn: () => api.jobs({ status: "matched", sort }) });
  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [jobType, setJobType] = useState("");
  const source = jobs.data?.items ?? [];
  const filtered = source.filter((job) =>
    `${job.title} ${job.company ?? ""} ${job.location ?? ""}`.toLowerCase().includes(query.toLowerCase()) &&
    (job.location ?? "").toLowerCase().includes(location.toLowerCase()) &&
    (!jobType || (job.job_type ?? "").split(",").includes(jobType)),
  );

  return (
    <div className="page-stack">
      <PageHeading eyebrow="JOB DISCOVERY" title="Find jobs" description="Browse roles matched to your resume, skills, and experience." />
      <section className="job-toolbar">
        <label className="search-field"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search job titles or companies" /></label>
        <label className="toolbar-select"><MapPin size={15} /><input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Location" /></label>
        <select aria-label="Job type" value={jobType} onChange={(event) => setJobType(event.target.value)}>
          <option value="">All job types</option><option value="internship">Internship</option><option value="fulltime">Full-time</option>
          <option value="parttime">Part-time</option><option value="contract">Contract</option>
        </select>
        <button className="sort-button" onClick={() => setSort((value) => value === "match" ? "newest" : "match")}>{sort === "match" ? "Best match" : "Newest"} <ChevronDown size={14} /></button>
      </section>
      <div className="job-list">
        {filtered.map((job, index) => (
          <article className="job-card" key={job.title + index}>
            <div className="job-card-main">
              <div className="company-mark">{(job.company ?? "C").slice(0, 1)}</div>
              <div><h2>{job.title}</h2><p>{job.company ?? "Company"} <span>·</span> {job.location ?? "Remote"} <span>·</span> {job.work_mode ?? "Full-time"}</p></div>
            </div>
            <div className="job-card-end">
              <strong>{job.salary_monthly_max ? `${job.salary_currency ?? "INR"} ${Math.round(job.salary_monthly_max).toLocaleString()}` : "Salary not listed"}</strong>
              <div><span>{job.match_score === null ? "Score unavailable" : `${job.match_score}% resume fit`}</span><a href={job.job_url} target="_blank" rel="noreferrer">View job <ExternalLink size={13} /></a></div>
            </div>
          </article>
        ))}
        {jobs.isPending && <p className="job-empty">Loading resume-matched jobs…</p>}
        {jobs.isError && <p className="job-empty">Could not load matched jobs: {jobs.error.message}</p>}
        {!jobs.isPending && !jobs.isError && filtered.length === 0 && (
          <p className="job-empty">{query ? "No matched jobs fit that search." : "No resume-matched jobs yet. Upload and confirm a résumé, then start a search from the dashboard."}</p>
        )}
      </div>
      <div className="pagination"><span>Showing {filtered.length} of {jobs.data?.total ?? 0} matched jobs</span></div>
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
  const queryClient = useQueryClient();
  const resumes = useQuery({ queryKey: ["resume-profiles"], queryFn: api.resumeProfiles });
  const activate = useMutation({
    mutationFn: ({ profileId, versionNo }: { profileId: number; versionNo: number }) =>
      api.activateResumeVersion(profileId, versionNo),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["resume-profiles"] });
    },
  });
  return (
    <div className="page-stack">
      <PageHeading eyebrow="DOCUMENT LIBRARY" title="Resumes" description="Manage the files you use to match with jobs and apply." />
      <section className="resume-grid">
        <div className="resume-panel">
          <div className="resume-count"><strong>Your résumé profiles</strong><span>{resumes.data?.length ?? 0}</span></div>
          {resumes.data?.map((resume) => {
            const latestVersionNo = resume.latest_version_no;
            return (
              <article className="resume-file" key={resume.id}>
                <span className="file-icon"><FileText size={18} /></span>
                <div>
                  <strong>{resume.label}</strong>
                  <p>{resume.track_tag.replace(/_/g, " ")} · {resume.latest_status ?? "No parsed version"} · {resume.active_version_no === null ? "Not confirmed" : `Active v${resume.active_version_no}`}</p>
                </div>
                {resume.latest_status === "draft" && latestVersionNo !== null
                  ? <button onClick={() => activate.mutate({ profileId: resume.id, versionNo: latestVersionNo })} disabled={activate.isPending}>Confirm latest</button>
                  : resume.active_version_no !== null && <b className="primary-badge">Confirmed</b>}
              </article>
            );
          })}
          {resumes.isPending && <p className="job-empty">Loading your résumé profiles…</p>}
          {resumes.isError && <p className="job-empty">Could not load résumé profiles: {resumes.error.message}</p>}
          {!resumes.isPending && !resumes.isError && resumes.data?.length === 0 && (
            <p className="job-empty">No résumés uploaded yet. Add one to start finding relevant jobs.</p>
          )}
          {activate.isError && <p className="job-empty" role="alert">Could not confirm résumé: {activate.error.message}</p>}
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
  const queryClient = useQueryClient();
  const [trackTag, setTrackTag] = useState("");
  const [showProfileForm, setShowProfileForm] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [searchTerms, setSearchTerms] = useState("");
  const [location, setLocation] = useState("");
  const [country, setCountry] = useState<SearchProfileInput["country"]>("india");
  const [jobType, setJobType] = useState<SearchProfileInput["job_type"]>("fulltime");
  const [workModes, setWorkModes] = useState<SearchProfileInput["work_modes"]>(["remote", "hybrid", "onsite"]);
  const [sites, setSites] = useState<SearchProfileInput["sites"]>(["linkedin", "indeed"]);
  const tracks = useQuery({ queryKey: ["tracks"], queryFn: api.tracks });
  const profile = useQuery({
    queryKey: ["profile-pii"],
    queryFn: api.profilePii,
    retry: false,
  });
  const upload = useMutation({
    mutationFn: async ({ file, tag }: { file: File; tag: string }) => {
      const profiles = await api.resumeProfiles();
      const sameTrack = profiles.filter((item) => item.track_tag === tag);
      const target = sameTrack.find((item) => item.is_active && item.active_version_no !== null)
        ?? sameTrack.find((item) => item.is_active);
      return api.uploadResume(file, tag, target?.id);
    },
    onSuccess: async () => {
      setSearchTerms(defaultSearchTerms(trackTag));
      setUploadError("");
      await queryClient.invalidateQueries({ queryKey: ["resume-profiles"] });
    },
  });
  const findJobs = useMutation({
    mutationFn: async (preferences: SearchProfileInput) => {
      const version = upload.data;
      if (!version) throw new Error("Upload a résumé before starting a search.");
      await api.activateResumeVersion(version.profile_id, version.version_no);
      const existing = (await api.searchProfiles()).find((item) => item.track_tag === preferences.track_tag);
      const searchProfile = existing
        ? await api.updateSearchProfile(existing.id, preferences)
        : await api.createSearchProfile(preferences);
      return api.startSearch(searchProfile.id);
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["search-runs"] }),
        queryClient.invalidateQueries({ queryKey: ["search-profiles"] }),
        queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      ]);
    },
  });

  function chooseFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    setUploadError("");
    if (file && trackTag) {
      if (profile.error instanceof ApiError && profile.error.status === 404) {
        setShowProfileForm(true);
      } else if (profile.isError) {
        setUploadError(`Could not check your saved profile details: ${profile.error.message}`);
      } else if (profile.isSuccess) {
        upload.mutate({ file, tag: trackTag });
      }
    }
    event.target.value = "";
  }

  function startSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const terms = searchTerms.split(",").map((term) => term.trim()).filter(Boolean);
    if (terms.length === 0 || terms.length > 3) {
      setUploadError("Enter one to three job titles, separated by commas.");
      return;
    }
    if (workModes.length === 0 || sites.length === 0) {
      setUploadError("Choose at least one work mode and one job site.");
      return;
    }
    setUploadError("");
    findJobs.mutate({
      track_tag: trackTag,
      label: `${trackTag} job search`,
      search_terms: terms,
      job_type: jobType,
      location,
      country,
      work_modes: workModes,
      min_stipend_monthly: null,
      currency: currencyForCountry(country),
      sites,
      posted_within_days: 14,
    });
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setProfileError("");
    try {
      await api.saveProfilePii({
        full_name: String(form.get("full_name") ?? ""),
        email: String(form.get("email") ?? ""),
        phone: String(form.get("phone") ?? ""),
        linkedin_url: String(form.get("linkedin_url") ?? ""),
        github_url: String(form.get("github_url") ?? "") || null,
        portfolio_url: String(form.get("portfolio_url") ?? "") || null,
        other_links: [],
      });
      await queryClient.invalidateQueries({ queryKey: ["profile-pii"] });
      setShowProfileForm(false);
    } catch (error) {
      setProfileError(error instanceof Error ? error.message : "Could not save profile details.");
    }
  }

  return (
    <div className="resume-uploader">
      <label className="resume-track-picker">
        Résumé type
        <select
          value={trackTag}
          onChange={(event) => {
            if (event.target.value !== trackTag) {
              upload.reset();
              findJobs.reset();
            }
            setTrackTag(event.target.value);
            setSearchTerms(defaultSearchTerms(event.target.value));
          }}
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
        disabled={!trackTag || tracks.isPending || tracks.isError || upload.isPending || profile.isPending}
      >
        {upload.isPending ? "Uploading…" : "Browse files"}
      </button>
      {uploadError && <p className="resume-upload-feedback" role="alert">{uploadError}</p>}
      {(showProfileForm || (profile.error instanceof ApiError && profile.error.status === 404 && trackTag)) && (
        <form className="profile-details-form" onSubmit={saveProfile}>
          <strong>Save your profile details</strong>
          <p>These details are required once so the upload can redact your résumé safely.</p>
          <input name="full_name" placeholder="Full name" required minLength={2} />
          <input name="email" type="email" placeholder="Email address" required />
          <input name="phone" placeholder="Phone (for example +1 555 123 4567)" required />
          <input name="linkedin_url" type="url" placeholder="LinkedIn URL" required />
          <input name="github_url" type="url" placeholder="GitHub URL (optional)" />
          <input name="portfolio_url" type="url" placeholder="Portfolio URL (optional)" />
          {profileError && <p className="resume-upload-feedback">{profileError}</p>}
          <button type="submit" className="resume-browse-button">Save profile</button>
        </form>
      )}
      {tracks.isError && <p className="resume-upload-feedback" role="alert">Could not load résumé types: {tracks.error.message}</p>}
      {upload.isError && <p className="resume-upload-feedback" role="alert">Upload failed: {upload.error.message}</p>}
      {!trackTag && !tracks.isPending && <p className="resume-upload-feedback">Choose a résumé type to continue.</p>}
      {upload.data && (
        <form className="profile-details-form search-preferences-form" onSubmit={startSearch}>
          <strong>Résumé parsed — confirm it and choose your search</strong>
          <p>Only confirmed résumés are used for matching. Review the parsed details, then set the jobs and location you want.</p>
          <details>
            <summary>Review parsed résumé details</summary>
            <pre>{JSON.stringify(upload.data.parsed_json, null, 2)}</pre>
          </details>
          <label>Job titles (up to 3, comma-separated)
            <input value={searchTerms} onChange={(event) => setSearchTerms(event.target.value)} required />
          </label>
          <label>City or region
            <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="e.g. Toronto or Remote" required />
          </label>
          <label>Country
            <select value={country} onChange={(event) => setCountry(event.target.value as SearchProfileInput["country"])}>
              <option value="india">India</option><option value="usa">United States</option><option value="uk">United Kingdom</option>
              <option value="canada">Canada</option><option value="australia">Australia</option><option value="singapore">Singapore</option><option value="germany">Germany</option>
            </select>
          </label>
          <label>Job type
            <select value={jobType} onChange={(event) => setJobType(event.target.value as SearchProfileInput["job_type"])}>
              <option value="fulltime">Full-time</option><option value="internship">Internship</option>
              <option value="parttime">Part-time</option><option value="contract">Contract</option>
            </select>
          </label>
          <fieldset>
            <legend>Work modes</legend>
            {(["remote", "hybrid", "onsite"] as const).map((mode) => (
              <label key={mode}><input type="checkbox" checked={workModes.includes(mode)} onChange={() => {
                setWorkModes((current) => current.includes(mode) ? current.filter((value) => value !== mode) : [...current, mode]);
              }} />{mode}</label>
            ))}
          </fieldset>
          <fieldset>
            <legend>Job sites</legend>
            {(["linkedin", "naukri", "indeed"] as const).map((site) => (
              <label key={site}><input type="checkbox" checked={sites.includes(site)} onChange={() => {
                setSites((current) => current.includes(site) ? current.filter((value) => value !== site) : [...current, site]);
              }} />{site}</label>
            ))}
          </fieldset>
          {findJobs.isError && <p className="resume-upload-feedback" role="alert">Could not start search: {findJobs.error.message}</p>}
          {findJobs.data && <p className="resume-upload-feedback" role="status">
            {findJobs.data.status === "running"
              ? "Search started. We’ll show confirmed resume matches on your dashboard as results finish."
              : `Search ${findJobs.data.status}. ${findJobs.data.stored_count} jobs found; check the dashboard for resume matches.`}
          </p>}
          <button type="submit" className="resume-browse-button" disabled={findJobs.isPending || upload.isPending}>
            {findJobs.isPending ? "Starting search…" : "Confirm résumé & find jobs"}
          </button>
        </form>
      )}
      {!upload.data && !upload.isError && !tracks.isError && trackTag && !upload.isPending && (
        <p className="resume-upload-feedback" role="status" aria-live="polite">
          Select a PDF résumé to parse it. You’ll confirm it before any job matching starts.
        </p>
      )}
    </div>
  );
}

function defaultSearchTerms(trackTag: string) {
  const defaults: Record<string, string> = {
    ai_ml: "Machine Learning Engineer, AI Engineer",
    frontend_web: "Frontend Developer, UI Engineer",
    full_stack: "Full Stack Developer, Software Engineer",
    cybersecurity: "Cybersecurity Analyst, Security Engineer",
  };
  return defaults[trackTag] ?? "";
}

function currencyForCountry(country: SearchProfileInput["country"]): SearchProfileInput["currency"] {
  const currencies: Record<SearchProfileInput["country"], SearchProfileInput["currency"]> = {
    india: "INR", usa: "USD", uk: "GBP", canada: "CAD", australia: "AUD", singapore: "SGD", germany: "EUR",
  };
  return currencies[country];
}

function remainingMatchCount(run: SearchRun) {
  const matching = run.audit.matching;
  if (typeof matching !== "object" || matching === null || !("remaining" in matching)) return 0;
  return typeof matching.remaining === "number" ? matching.remaining : 0;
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
      <div className="recommendation-end"><strong>{job.match_score === null ? "Score unavailable" : `${job.match_score}% resume fit`}</strong><span>{formatDate(job.date_posted)}</span></div>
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
