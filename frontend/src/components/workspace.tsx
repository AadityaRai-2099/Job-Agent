import { useMemo, useState, type FormEvent } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  BriefcaseBusiness,
  Building2,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Clock3,
  ExternalLink,
  FileSearch,
  LayoutDashboard,
  LogOut,
  MapPin,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Target,
  X,
} from "lucide-react";
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import type {
  Job,
  JobStats,
  SearchProfile,
  SearchProfileInput,
  Track,
  User,
} from "@/lib/api-contract";
import { api } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type Props = { user: User };
type Page = "overview" | "searches";

export function Workspace({ user }: Props) {
  const queryClient = useQueryClient();
  const [page, setPage] = useState<Page>("overview");
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const stats = useQuery({ queryKey: ["job-stats"], queryFn: api.stats });
  const tracks = useQuery({ queryKey: ["tracks"], queryFn: api.tracks });
  const profiles = useQuery({
    queryKey: ["search-profiles"],
    queryFn: api.searchProfiles,
  });
  const runs = useQuery({ queryKey: ["search-runs"], queryFn: api.runs });
  const logout = useMutation({
    mutationFn: api.logout,
    onSuccess: () => {
      queryClient.clear();
    },
  });
  const allJobs = jobs.data?.items ?? [];
  const totalJobs = stats.data?.reduce((sum, item) => sum + item.total, 0) ?? 0;
  const averageTrust = getAverageTrust(stats.data ?? []);
  const withSalary =
    stats.data?.reduce((sum, item) => sum + item.with_salary, 0) ?? 0;

  return (
    <div className="min-h-screen bg-background">
      <aside className="fixed inset-y-0 left-0 z-10 hidden w-[248px] flex-col border-r bg-white lg:flex">
        <div className="flex h-[76px] items-center gap-3 border-b px-6">
          <span className="grid size-9 place-items-center rounded-xl bg-primary text-primary-foreground">
            <BriefcaseBusiness className="size-[18px]" />
          </span>
          <span className="font-semibold tracking-tight">jobagent</span>
          <span className="ml-auto rounded-md border bg-muted px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
            Beta
          </span>
        </div>
        <div className="px-4 pt-7">
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
            Workspace
          </p>
          <nav className="space-y-1">
            <NavButton
              active={page === "overview"}
              icon={<LayoutDashboard className="size-4" />}
              onClick={() => setPage("overview")}
            >
              Opportunities
            </NavButton>
            <NavButton
              active={page === "searches"}
              icon={<Target className="size-4" />}
              onClick={() => setPage("searches")}
            >
              Search profiles
              {profiles.data && profiles.data.length > 0 && (
                <span className="ml-auto rounded-md bg-white px-2 py-0.5 text-xs text-muted-foreground">
                  {profiles.data.length}
                </span>
              )}
            </NavButton>
          </nav>
        </div>
        <div className="mt-auto border-t p-4">
          <div className="flex items-center gap-3 rounded-lg bg-muted/60 p-3">
            <span className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-100 text-sm font-semibold text-blue-700">
              {user.username.slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{user.username}</p>
              <p className="text-xs text-muted-foreground">Personal workspace</p>
            </div>
            <button
              aria-label="Sign out"
              className="rounded-md p-1.5 text-muted-foreground hover:bg-white hover:text-foreground"
              disabled={logout.isPending}
              onClick={() => logout.mutate()}
              title="Sign out"
            >
              <LogOut className="size-4" />
            </button>
          </div>
          {logout.error && (
            <p className="mt-2 text-xs text-destructive">{logout.error.message}</p>
          )}
        </div>
      </aside>

      <div className="lg:pl-[248px]">
        <header className="sticky top-0 z-10 flex h-[76px] items-center justify-between border-b bg-white/90 px-5 backdrop-blur md:px-8">
          <div className="flex items-center gap-3 lg:hidden">
            <span className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
              <BriefcaseBusiness className="size-4" />
            </span>
            <span className="font-semibold">jobagent</span>
          </div>
          <div className="hidden text-sm text-muted-foreground sm:block">
            Workspace <span className="mx-2 text-border">/</span>
            <span className="font-medium text-foreground">
              {page === "overview" ? "Opportunities" : "Search profiles"}
            </span>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-xs text-muted-foreground sm:inline">
              Signed in as <span className="font-medium text-foreground">{user.username}</span>
            </span>
            <button
              className="grid size-9 place-items-center rounded-lg border text-muted-foreground hover:bg-muted lg:hidden"
              onClick={() => logout.mutate()}
              title="Sign out"
            >
              <LogOut className="size-4" />
            </button>
            <div className="grid size-9 place-items-center rounded-full bg-blue-100 text-xs font-semibold text-blue-700">
              {user.username.slice(0, 1).toUpperCase()}
            </div>
          </div>
        </header>

        <main className="mx-auto max-w-[1440px] px-5 py-7 md:px-8 md:py-9">
          {page === "overview" ? (
            <Overview
              averageTrust={averageTrust}
              jobs={allJobs}
              jobsError={jobs.error?.message}
              jobsPending={jobs.isPending}
              onCreateSearch={() => setPage("searches")}
              onRefresh={() => void jobs.refetch()}
              profiles={profiles.data ?? []}
              profilesError={profiles.error?.message}
              profilesPending={profiles.isPending}
              runs={runs.data ?? []}
              runsError={runs.error?.message}
              runsPending={runs.isPending}
              statsError={stats.error?.message}
              statsPending={stats.isPending}
              totalJobs={totalJobs}
              withSalary={withSalary}
            />
          ) : (
            <SearchesPage
              profiles={profiles.data ?? []}
              profilesError={profiles.error?.message}
              profilesPending={profiles.isPending}
              tracks={tracks.data ?? []}
              tracksError={tracks.error?.message}
              tracksPending={tracks.isPending}
            />
          )}
        </main>
      </div>
    </div>
  );
}

function Overview({
  averageTrust,
  jobs,
  jobsError,
  jobsPending,
  onCreateSearch,
  onRefresh,
  profiles,
  profilesError,
  profilesPending,
  runs,
  runsError,
  runsPending,
  statsError,
  statsPending,
  totalJobs,
  withSalary,
}: {
  averageTrust: number;
  jobs: Job[];
  jobsError?: string;
  jobsPending: boolean;
  onCreateSearch: () => void;
  onRefresh: () => void;
  profiles: SearchProfile[];
  profilesError?: string;
  profilesPending: boolean;
  runs: { id: number; status: string; started_at: string; stored_count: number }[];
  runsError?: string;
  runsPending: boolean;
  statsError?: string;
  statsPending: boolean;
  totalJobs: number;
  withSalary: number;
}) {
  const latestRun = runs[0];
  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-primary">Your workspace</p>
          <h1 className="mt-1 text-[28px] font-semibold tracking-tight md:text-[32px]">
            Good things are in reach.
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            A clear view of your search, all in one place.
          </p>
        </div>
        <Button onClick={onCreateSearch}>
          <Plus className="size-4" />
          Create a search
        </Button>
      </div>

      {(statsError || jobsError || profilesError || runsError) && (
        <ErrorNotice
          message={statsError ?? jobsError ?? profilesError ?? runsError ?? ""}
          title="Some workspace data could not be loaded"
        />
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={<BriefcaseBusiness className="size-[18px]" />}
          label="Opportunities"
          loading={jobsPending || statsPending}
          value={totalJobs.toLocaleString()}
        />
        <StatCard
          icon={<ShieldCheck className="size-[18px]" />}
          label="Average trust score"
          loading={statsPending}
          subtext="Across your discovered jobs"
          value={statsPending ? "—" : `${averageTrust.toFixed(1)} / 5`}
        />
        <StatCard
          icon={<Sparkles className="size-[18px]" />}
          label="With salary details"
          loading={statsPending}
          subtext={totalJobs ? `${Math.round((withSalary / totalJobs) * 100)}% of results` : "As listings arrive"}
          value={withSalary.toLocaleString()}
        />
        <StatCard
          icon={<Target className="size-[18px]" />}
          label="Saved searches"
          loading={profilesPending}
          value={profilesPending ? "—" : String(profiles.length)}
        />
      </div>

      <Card className="overflow-hidden">
        <CardHeader className="flex-row items-center justify-between border-b px-5 py-4">
          <div>
            <CardTitle className="text-base">Latest opportunities</CardTitle>
            <p className="mt-1 text-xs text-muted-foreground">
              Job listings collected by your searches
            </p>
          </div>
          <Button onClick={onRefresh} size="sm" variant="outline">
            Refresh
          </Button>
        </CardHeader>
        {jobsPending ? (
          <div className="space-y-3 p-6">
            {[1, 2, 3].map((item) => (
              <div className="h-12 animate-pulse rounded-lg bg-muted" key={item} />
            ))}
          </div>
        ) : jobs.length === 0 ? (
          <div className="flex min-h-[300px] flex-col items-center justify-center px-6 text-center">
            <span className="grid size-12 place-items-center rounded-2xl bg-blue-50 text-primary">
              <FileSearch className="size-6" />
            </span>
            <h3 className="mt-4 font-semibold">Your next opportunity starts here</h3>
            <p className="mt-1 max-w-sm text-sm leading-6 text-muted-foreground">
              Set up a search profile and Job Agent will gather matching roles
              into this workspace.
            </p>
            <Button className="mt-5" onClick={onCreateSearch} size="sm">
              <Plus className="size-4" />
              Create a search
            </Button>
            {latestRun && (
              <p className="mt-4 text-xs text-muted-foreground">
                Latest run: {latestRun.status} · {formatDate(latestRun.started_at)}
              </p>
            )}
          </div>
        ) : (
          <JobTable jobs={jobs} />
        )}
      </Card>

      {latestRun && (
        <div className="flex items-center gap-3 text-xs text-muted-foreground">
          <Clock3 className="size-4" />
          Latest search run is <span className="font-medium text-foreground">{latestRun.status}</span>
          <span>·</span>
          {latestRun.stored_count} listings · {formatDate(latestRun.started_at)}
          {runsPending && <span className="animate-pulse">Updating…</span>}
        </div>
      )}
    </div>
  );
}

function StatCard({
  icon,
  label,
  loading,
  subtext,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  loading: boolean;
  subtext?: string;
  value: string;
}) {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="flex items-start justify-between">
          <p className="text-sm text-muted-foreground">{label}</p>
          <span className="grid size-8 place-items-center rounded-lg bg-blue-50 text-primary">
            {icon}
          </span>
        </div>
        <p className="mt-4 text-[26px] font-semibold tracking-tight">
          {loading ? <span className="text-muted-foreground">—</span> : value}
        </p>
        {subtext && <p className="mt-1 text-xs text-muted-foreground">{subtext}</p>}
      </CardContent>
    </Card>
  );
}

function JobTable({ jobs }: { jobs: Job[] }) {
  const [globalFilter, setGlobalFilter] = useState("");
  const [sorting, setSorting] = useState<SortingState>([
    { id: "date_posted", desc: true },
  ]);
  const columns = useMemo<ColumnDef<Job>[]>(
    () => [
      {
        accessorKey: "title",
        header: "Role",
        cell: ({ row }) => (
          <a
            className="block min-w-[190px] max-w-[310px] text-sm font-semibold text-foreground hover:text-primary hover:underline"
            href={row.original.job_url}
            rel="noreferrer"
            target="_blank"
          >
            <span className="line-clamp-1">{row.original.title}</span>
            <span className="mt-1 block truncate text-xs font-normal text-muted-foreground">
              {row.original.company || "Company not listed"}
            </span>
          </a>
        ),
      },
      {
        accessorKey: "location",
        header: "Location",
        cell: ({ row }) => (
          <span className="flex min-w-[120px] items-center gap-1.5 text-sm text-muted-foreground">
            <MapPin className="size-3.5 shrink-0" />
            <span className="truncate">{row.original.location || row.original.work_mode}</span>
          </span>
        ),
      },
      {
        accessorKey: "site",
        header: "Source",
        cell: ({ row }) => (
          <Badge className="capitalize">{row.original.site}</Badge>
        ),
      },
      {
        accessorKey: "trust_score",
        header: "Trust",
        cell: ({ row }) => (
          <span className="flex min-w-[92px] items-center gap-2">
            <span
              className={cn(
                "size-2 rounded-full",
                row.original.trust_score >= 4
                  ? "bg-emerald-500"
                  : row.original.trust_score >= 3
                    ? "bg-amber-400"
                    : "bg-red-400",
              )}
            />
            <span className="text-sm font-medium">{row.original.trust_score}/5</span>
          </span>
        ),
      },
      {
        accessorKey: "salary_monthly_max",
        header: "Monthly salary",
        cell: ({ row }) => {
          const salary = row.original.salary_monthly_max;
          return (
            <span className="whitespace-nowrap text-sm text-muted-foreground">
              {salary === null
                ? "Not listed"
                : `${row.original.salary_currency ?? "INR"} ${Math.round(salary).toLocaleString()}`}
            </span>
          );
        },
      },
      {
        accessorKey: "date_posted",
        header: "Posted",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-sm text-muted-foreground">
            {formatDate(row.original.date_posted)}
          </span>
        ),
      },
      {
        id: "open",
        header: "",
        cell: ({ row }) => (
          <a
            aria-label={`Open ${row.original.title}`}
            className="grid size-8 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-primary"
            href={row.original.job_url}
            rel="noreferrer"
            target="_blank"
          >
            <ExternalLink className="size-4" />
          </a>
        ),
      },
    ],
    [],
  );
  const table = useReactTable({
    data: jobs,
    columns,
    state: { globalFilter, sorting },
    onGlobalFilterChange: setGlobalFilter,
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
  });

  return (
    <>
      <div className="flex flex-col gap-3 border-b p-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="h-9 pl-9"
            onChange={(event) => setGlobalFilter(event.target.value)}
            placeholder="Search roles, companies…"
            value={globalFilter}
          />
        </div>
        <p className="text-xs text-muted-foreground">
          {table.getFilteredRowModel().rows.length} opportunities
        </p>
      </div>
      <Table>
        <TableHeader>
          {table.getHeaderGroups().map((headerGroup) => (
            <TableRow className="hover:bg-transparent" key={headerGroup.id}>
              {headerGroup.headers.map((header) => (
                <TableHead className="whitespace-nowrap" key={header.id}>
                  {header.isPlaceholder ? null : (
                    <button
                      className={cn(
                        "inline-flex items-center gap-1.5",
                        header.column.getCanSort() && "hover:text-foreground",
                      )}
                      disabled={!header.column.getCanSort()}
                      onClick={header.column.getToggleSortingHandler()}
                    >
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      {header.column.getCanSort() &&
                        (header.column.getIsSorted() === "asc" ? (
                          <ArrowUp className="size-3.5" />
                        ) : header.column.getIsSorted() === "desc" ? (
                          <ArrowDown className="size-3.5" />
                        ) : (
                          <ArrowUpDown className="size-3.5 opacity-40" />
                        ))}
                    </button>
                  )}
                </TableHead>
              ))}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {table.getRowModel().rows.map((row) => (
            <TableRow key={row.id}>
              {row.getVisibleCells().map((cell) => (
                <TableCell key={cell.id}>
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </TableCell>
              ))}
            </TableRow>
          ))}
          {table.getRowModel().rows.length === 0 && (
            <TableRow>
              <TableCell className="h-28 text-center text-muted-foreground" colSpan={columns.length}>
                No opportunities match that search.
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
      <div className="flex items-center justify-between border-t px-5 py-3">
        <p className="text-xs text-muted-foreground">
          Page {table.getState().pagination.pageIndex + 1} of{" "}
          {Math.max(table.getPageCount(), 1)}
        </p>
        <div className="flex gap-2">
          <Button
            aria-label="Previous page"
            disabled={!table.getCanPreviousPage()}
            onClick={() => table.previousPage()}
            size="icon"
            variant="outline"
          >
            <ChevronLeft className="size-4" />
          </Button>
          <Button
            aria-label="Next page"
            disabled={!table.getCanNextPage()}
            onClick={() => table.nextPage()}
            size="icon"
            variant="outline"
          >
            <ChevronRight className="size-4" />
          </Button>
        </div>
      </div>
    </>
  );
}

function SearchesPage({
  profiles,
  profilesError,
  profilesPending,
  tracks,
  tracksError,
  tracksPending,
}: {
  profiles: SearchProfile[];
  profilesError?: string;
  profilesPending: boolean;
  tracks: Track[];
  tracksError?: string;
  tracksPending: boolean;
}) {
  const [dialogOpen, setDialogOpen] = useState(false);
  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-primary">Make it yours</p>
          <h1 className="mt-1 text-[28px] font-semibold tracking-tight md:text-[32px]">
            Search profiles
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Save the roles, locations, and sources you want to explore.
          </p>
        </div>
        <Button disabled={tracksPending || !!tracksError} onClick={() => setDialogOpen(true)}>
          <Plus className="size-4" />
          New search profile
        </Button>
      </div>
      {(profilesError || tracksError) && (
        <ErrorNotice
          message={profilesError ?? tracksError ?? ""}
          title="Search profiles could not be loaded"
        />
      )}
      {profilesPending || tracksPending ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[1, 2].map((item) => (
            <div className="h-52 animate-pulse rounded-xl border bg-white" key={item} />
          ))}
        </div>
      ) : profiles.length === 0 ? (
        <Card>
          <div className="flex min-h-[320px] flex-col items-center justify-center px-6 text-center">
            <span className="grid size-12 place-items-center rounded-2xl bg-blue-50 text-primary">
              <Search className="size-6" />
            </span>
            <h2 className="mt-4 font-semibold">Start with a search profile</h2>
            <p className="mt-1 max-w-sm text-sm leading-6 text-muted-foreground">
              Choose a career track, a role, and a location. You can update your
              search whenever your plans change.
            </p>
            <Button className="mt-5" onClick={() => setDialogOpen(true)} size="sm">
              <Plus className="size-4" />
              Create a search profile
            </Button>
          </div>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {profiles.map((profile) => (
            <SearchProfileCard key={profile.id} profile={profile} />
          ))}
        </div>
      )}
      {dialogOpen && (
        <SearchProfileDialog
          onClose={() => setDialogOpen(false)}
          tracks={tracks}
        />
      )}
    </div>
  );
}

function SearchProfileCard({ profile }: { profile: SearchProfile }) {
  const queryClient = useQueryClient();
  const run = useMutation({
    mutationFn: () => api.startSearch(profile.id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["search-runs"] });
      await queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between">
        <div className="min-w-0">
          <CardTitle className="truncate text-base">{profile.label}</CardTitle>
          <p className="mt-1 text-xs text-muted-foreground">
            {profile.track_tag.replaceAll("_", " ")}
          </p>
        </div>
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-primary">
          <Target className="size-[18px]" />
        </span>
      </CardHeader>
      <CardContent>
        <div className="space-y-2.5 text-sm text-muted-foreground">
          <p className="flex items-center gap-2">
            <Search className="size-3.5" />
            {profile.search_terms.join(", ")}
          </p>
          <p className="flex items-center gap-2">
            <MapPin className="size-3.5" />
            {profile.location}
          </p>
          <p className="flex items-center gap-2">
            <Building2 className="size-3.5" />
            {profile.sites.join(", ")}
          </p>
        </div>
        {run.error && (
          <p className="mt-3 text-xs text-destructive" role="alert">
            {run.error.message}
          </p>
        )}
        <div className="mt-5 flex items-center justify-between border-t pt-4">
          <span className="text-xs text-muted-foreground">
            Updated {formatDate(profile.updated_at)}
          </span>
          <Button
            disabled={run.isPending}
            onClick={() => run.mutate()}
            size="sm"
            variant="outline"
          >
            <Sparkles className="size-3.5" />
            {run.isPending ? "Starting…" : "Run search"}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function SearchProfileDialog({
  onClose,
  tracks,
}: {
  onClose: () => void;
  tracks: Track[];
}) {
  const queryClient = useQueryClient();
  const [trackTag, setTrackTag] = useState(tracks[0]?.slug ?? "");
  const [label, setLabel] = useState("");
  const [terms, setTerms] = useState("");
  const [location, setLocation] = useState("");
  const [sites, setSites] = useState<("linkedin" | "naukri" | "indeed")[]>([
    "linkedin",
  ]);
  const create = useMutation({
    mutationFn: (body: SearchProfileInput) => api.createSearchProfile(body),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["search-profiles"] });
      onClose();
    },
  });
  const availableSites = [
    { id: "linkedin", label: "LinkedIn" },
    { id: "naukri", label: "Naukri" },
    { id: "indeed", label: "Indeed" },
  ] as const;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const searchTerms = terms
      .split(",")
      .map((term) => term.trim())
      .filter(Boolean);
    create.mutate({
      track_tag: trackTag,
      label,
      search_terms: searchTerms,
      job_type: "fulltime",
      location,
      country: "india",
      work_modes: ["remote", "hybrid", "onsite"],
      currency: "INR",
      sites,
      posted_within_days: 14,
    });
  }

  return (
    <div
      className="fixed inset-0 z-30 grid place-items-center bg-slate-950/40 p-4 backdrop-blur-[2px]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <Card aria-labelledby="create-search-title" className="w-full max-w-lg shadow-xl" role="dialog" aria-modal="true">
        <CardHeader className="flex-row items-start justify-between border-b">
          <div>
            <CardTitle className="text-lg" id="create-search-title">
              Create a search profile
            </CardTitle>
            <p className="mt-1 text-sm text-muted-foreground">
              Set up a focused search for the roles you want.
            </p>
          </div>
          <button
            aria-label="Close dialog"
            className="rounded-md p-1.5 text-muted-foreground hover:bg-muted"
            onClick={onClose}
            type="button"
          >
            <X className="size-4" />
          </button>
        </CardHeader>
        <CardContent className="p-5">
          <form className="space-y-4" onSubmit={submit}>
            <label className="block space-y-1.5 text-sm font-medium">
              Career track
              <select
                className="h-10 w-full rounded-lg border border-input bg-white px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                onChange={(event) => setTrackTag(event.target.value)}
                required
                value={trackTag}
              >
                {tracks.map((track) => (
                  <option key={track.slug} value={track.slug}>
                    {track.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Profile name
              <Input
                maxLength={80}
                onChange={(event) => setLabel(event.target.value)}
                placeholder="e.g. Frontend roles in Bengaluru"
                required
                value={label}
              />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Job titles{" "}
              <span className="font-normal text-muted-foreground">
                (comma separated, up to 3)
              </span>
              <Input
                onChange={(event) => setTerms(event.target.value)}
                placeholder="Frontend Engineer, React Developer"
                required
                value={terms}
              />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Location
              <Input
                maxLength={80}
                onChange={(event) => setLocation(event.target.value)}
                placeholder="Bengaluru, India"
                required
                value={location}
              />
            </label>
            <fieldset>
              <legend className="mb-2 text-sm font-medium">Job sources</legend>
              <div className="flex flex-wrap gap-2">
                {availableSites.map((site) => {
                  const checked = sites.includes(site.id);
                  return (
                    <label
                      className={cn(
                        "flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors",
                        checked
                          ? "border-primary/40 bg-blue-50 text-primary"
                          : "text-muted-foreground hover:bg-muted",
                      )}
                      key={site.id}
                    >
                      <input
                        checked={checked}
                        className="accent-blue-600"
                        onChange={() =>
                          setSites((current) =>
                            checked
                              ? current.filter((value) => value !== site.id)
                              : [...current, site.id],
                          )
                        }
                        type="checkbox"
                      />
                      {site.label}
                    </label>
                  );
                })}
              </div>
            </fieldset>
            {create.error && (
              <p className="text-sm text-destructive" role="alert">
                {create.error.message}
              </p>
            )}
            <div className="flex justify-end gap-2 border-t pt-4">
              <Button onClick={onClose} type="button" variant="ghost">
                Cancel
              </Button>
              <Button
                disabled={
                  create.isPending ||
                  !trackTag ||
                  sites.length === 0 ||
                  terms.split(",").filter((term) => term.trim()).length > 3
                }
                type="submit"
              >
                {create.isPending ? "Saving…" : "Save search profile"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

function NavButton({
  active,
  children,
  icon,
  onClick,
}: {
  active: boolean;
  children: React.ReactNode;
  icon: React.ReactNode;
  onClick: () => void;
}) {
  return (
    <button
      className={cn(
        "flex h-10 w-full items-center gap-3 rounded-lg px-3 text-left text-sm transition-colors",
        active
          ? "bg-blue-50 font-medium text-primary"
          : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
      onClick={onClick}
    >
      {icon}
      {children}
    </button>
  );
}

function ErrorNotice({ message, title }: { message: string; title: string }) {
  return (
    <div
      className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950"
      role="alert"
    >
      <CircleHelp className="mt-0.5 size-4 shrink-0 text-amber-700" />
      <div>
        <p className="font-medium">{title}</p>
        <p className="mt-0.5 text-amber-900/80">{message}</p>
      </div>
    </div>
  );
}

function getAverageTrust(stats: JobStats[]) {
  const total = stats.reduce((sum, item) => sum + item.total, 0);
  if (!total) return 0;
  return (
    stats.reduce((sum, item) => sum + item.avg_trust * item.total, 0) / total
  );
}
