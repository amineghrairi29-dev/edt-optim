"use client";

import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiProblem, type ValidationReport } from "./client";
import {
  auth,
  branding,
  dashboard,
  scenarios,
  entityEndpoints,
  members,
  establishments,
  nlp,
  groupAliases,
  instance,
  publicLink,
  publicPages,
  settings,
  subjectColours,
  solves,
  terms,
  versions,
  type EntityKind,
  type EntityRow,
} from "./endpoints";
import type { TileName } from "@/lib/tiles";

/** Query keys: everything of an establishment starts with ["e", id]. */
export const keys = {
  me: ["me"] as const,
  establishments: ["establishments"] as const,
  members: (e: string) => ["e", e, "members"] as const,
  invitations: (e: string) => ["e", e, "invitations"] as const,
  establishment: (e: string) => ["e", e] as const,
  entities: (e: string, kind: EntityKind) => ["e", e, kind] as const,
  grid: (e: string) => ["e", e, "grid"] as const,
  weights: (e: string) => ["e", e, "weights"] as const,
  sessionRoomKinds: (e: string) => ["e", e, "session-room-kinds"] as const,
  semester: (e: string) => ["e", e, "semester"] as const,
  subjectColours: (e: string) => ["e", e, "subject-colours"] as const,
  validation: (e: string) => ["e", e, "validation"] as const,
  solves: (e: string) => ["e", e, "solves"] as const,
  solveDurations: (e: string) => ["e", e, "solve-durations"] as const,
  solve: (e: string, id: string) => ["e", e, "solves", id] as const,
  solveAssignments: (e: string, id: string) => ["e", e, "solves", id, "assignments"] as const,
  solveInstance: (e: string, id: string) => ["e", e, "solves", id, "instance"] as const,
  terms: (e: string) => ["e", e, "terms"] as const,
  dashboard: (e: string, termId: string) => ["e", e, "terms", termId, "dashboard"] as const,
  scenarios: (e: string, termId: string) => ["e", e, "terms", termId, "scenarios"] as const,
  scenario: (e: string, termId: string, id: string) =>
    ["e", e, "terms", termId, "scenarios", id] as const,
  versions: (e: string) => ["e", e, "versions"] as const,
  version: (e: string, id: string) => ["e", e, "versions", id] as const,
  versionAssignments: (e: string, id: string) => ["e", e, "versions", id, "assignments"] as const,
  versionInstance: (e: string, id: string) => ["e", e, "versions", id, "instance"] as const,
  versionEdits: (e: string, id: string) => ["e", e, "versions", id, "edits"] as const,
  versionDiff: (e: string, id: string, against: string) =>
    ["e", e, "versions", id, "diff", against] as const,
  publicLink: (e: string) => ["e", e, "public-link"] as const,
  interpretation: (e: string, id: string) => ["e", e, "nlp", id] as const,
  nlpSettings: (e: string) => ["e", e, "nlp", "settings"] as const,
  groupAliases: (e: string) => ["e", e, "group-aliases"] as const,
  branding: (e: string) => ["e", e, "branding"] as const,
  brandingCatalogue: ["branding-catalogue"] as const,
  publicIndex: (token: string) => ["public", token] as const,
  publicGroup: (token: string, group: string, subgroup: string | null) =>
    ["public", token, group, subgroup] as const,
};

/** The signed-in user. */
export function useMe() {
  return useQuery({ queryKey: keys.me, queryFn: auth.me, staleTime: 60_000 });
}

/** Role of the signed-in user here; null while unknown. */
export function useRole(e: string, enabled = true) {
  return useEstablishment(e, enabled).data?.role ?? null;
}

/** Admins change the data; readers only view and export. Unknown role: nothing to change. */
export function useCanEdit(e: string) {
  return useRole(e) === "admin";
}

export function useMembers(e: string) {
  return useQuery({ queryKey: keys.members(e), queryFn: () => members.list(e) });
}

export function useInvitations(e: string) {
  return useQuery({ queryKey: keys.invitations(e), queryFn: () => members.invitations(e) });
}

export function useEstablishments() {
  return useQuery({ queryKey: keys.establishments, queryFn: establishments.list });
}

export function useEstablishment(e: string, enabled = true) {
  return useQuery({
    queryKey: keys.establishment(e),
    queryFn: () => establishments.get(e),
    enabled,
  });
}

export function useEntities<K extends EntityKind>(e: string, kind: K, enabled = true) {
  return useQuery<EntityRow<K>[], ApiProblem>({
    queryKey: keys.entities(e, kind),
    enabled,
    queryFn: () => entityEndpoints[kind].list(e) as Promise<EntityRow<K>[]>,
  });
}

/**
 * Stored colour of each subject, deleted ones included (past runs still show them). Refetched
 * with the rest of the establishment's data: a new subject gets its colour on the server.
 */
export function useSubjectColours(e: string, enabled = true) {
  return useQuery({
    queryKey: keys.subjectColours(e),
    enabled,
    queryFn: () => subjectColours.list(e),
  });
}

export function useSetSubjectColour(e: string) {
  const client = useQueryClient();
  return useMutation<unknown, ApiProblem, { id: string; colour: TileName }>({
    mutationFn: ({ id, colour }) => subjectColours.set(e, id, colour),
    onSuccess: (_, { id, colour }) =>
      client.setQueryData<Record<string, TileName>>(keys.subjectColours(e), (current) => ({
        ...current,
        [id]: colour,
      })),
  });
}

/** The grid, or null when the establishment has none yet (404). */
export function useGrid(e: string) {
  return useQuery({
    queryKey: keys.grid(e),
    queryFn: async () => {
      try {
        return await settings.getGrid(e);
      } catch (error) {
        if ((error as ApiProblem).status === 404) return null;
        throw error;
      }
    },
  });
}

export function useWeights(e: string) {
  return useQuery({ queryKey: keys.weights(e), queryFn: () => settings.getWeights(e) });
}

export function useSessionRoomKinds(e: string) {
  return useQuery({
    queryKey: keys.sessionRoomKinds(e),
    queryFn: () => settings.getSessionRoomKinds(e),
  });
}

export function useSemester(e: string, enabled = true) {
  return useQuery({
    queryKey: keys.semester(e),
    queryFn: () => settings.getSemester(e),
    enabled,
  });
}

/**
 * Last report of `validate`, shared by the panel and the tables (rows in error). Only the
 * "Vérifier" button runs it.
 */
export function useValidation(e: string) {
  return useQuery<ValidationReport | null>({
    queryKey: keys.validation(e),
    queryFn: () => null,
    enabled: false,
    staleTime: Infinity,
  });
}

export function useRunValidation(e: string) {
  const client = useQueryClient();
  return useMutation<ValidationReport, ApiProblem>({
    mutationFn: () => instance.validate(e),
    onSuccess: (report) => client.setQueryData(keys.validation(e), report),
  });
}

/** After any write: refetch the establishment's data. */
export function useInvalidateEstablishment(e: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: keys.establishment(e) });
}

// --- solves -------------------------------------------------------------------------------

/** Durations offered by "Générer", by the size of the data (refreshed with it). */
export function useSolveDurations(e: string) {
  return useQuery({ queryKey: keys.solveDurations(e), queryFn: () => solves.durations(e) });
}

export function useSolves(e: string) {
  return useQuery({ queryKey: keys.solves(e), queryFn: () => solves.list(e) });
}

export function useSolve(e: string, id: string | null) {
  return useQuery({
    queryKey: keys.solve(e, id ?? ""),
    queryFn: () => solves.get(e, id ?? ""),
    enabled: id !== null,
  });
}

/** Stored sessions of a finished run (empty while it runs). */
export function useSolveAssignments(e: string, id: string | null, enabled: boolean) {
  return useQuery({
    queryKey: keys.solveAssignments(e, id ?? ""),
    queryFn: () => solves.assignments(e, id ?? ""),
    enabled: id !== null && enabled,
  });
}

/** The data a run was computed from: it never changes, so it is never refetched. */
export function useSolveInstance(e: string, id: string | null) {
  return useQuery({
    queryKey: keys.solveInstance(e, id ?? ""),
    queryFn: () => solves.instance(e, id ?? ""),
    enabled: id !== null,
    staleTime: Infinity,
  });
}

export function useStartSolve(e: string) {
  const client = useQueryClient();
  return useMutation<Awaited<ReturnType<typeof solves.start>>, ApiProblem, number>({
    mutationFn: (timeLimitS) => solves.start(e, timeLimitS),
    onSettled: () => client.invalidateQueries({ queryKey: keys.solves(e), exact: true }),
  });
}

export function useCancelSolve(e: string) {
  const client = useQueryClient();
  return useMutation<Awaited<ReturnType<typeof solves.cancel>>, ApiProblem, string>({
    mutationFn: (id) => solves.cancel(e, id),
    onSettled: () => client.invalidateQueries({ queryKey: keys.solves(e), exact: true }),
  });
}

export const termsQuery = (e: string) =>
  queryOptions({ queryKey: keys.terms(e), queryFn: () => terms.list(e) });

export function useTerms(e: string) {
  return useQuery(termsQuery(e));
}

export function useUpdateTerm(e: string) {
  const client = useQueryClient();
  return useMutation<
    Awaited<ReturnType<typeof terms.update>>,
    ApiProblem,
    { id: string; body: Parameters<typeof terms.update>[2] }
  >({
    mutationFn: ({ id, body }) => terms.update(e, id, body),
    onSuccess: () => void client.invalidateQueries({ queryKey: keys.terms(e) }),
  });
}

/** The public link, or null when there is none (404 `no_public_link`). */
export function usePublicLink(e: string) {
  return useQuery({
    queryKey: keys.publicLink(e),
    queryFn: async () => {
      try {
        return await publicLink.get(e);
      } catch (error) {
        if (error instanceof ApiProblem && error.status === 404) return null;
        throw error;
      }
    },
  });
}

export function useRegeneratePublicLink(e: string) {
  const client = useQueryClient();
  return useMutation<Awaited<ReturnType<typeof publicLink.regenerate>>, ApiProblem, void>({
    mutationFn: () => publicLink.regenerate(e),
    onSuccess: (link) => client.setQueryData(keys.publicLink(e), link),
  });
}

export function useRevokePublicLink(e: string) {
  const client = useQueryClient();
  return useMutation<unknown, ApiProblem, void>({
    mutationFn: () => publicLink.revoke(e),
    onSuccess: () => client.setQueryData(keys.publicLink(e), null),
  });
}

/** Group-name decisions remembered from the Excel imports. */
export function useGroupAliases(e: string) {
  return useQuery({ queryKey: keys.groupAliases(e), queryFn: () => groupAliases.list(e) });
}

export function useForgetGroupAlias(e: string) {
  const client = useQueryClient();
  return useMutation<unknown, ApiProblem, string>({
    mutationFn: (id) => groupAliases.remove(e, id),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.groupAliases(e) }),
  });
}

/** The charter as typed and as served; the catalogue never changes while the app runs. */
export function useBranding(e: string) {
  return useQuery({ queryKey: keys.branding(e), queryFn: () => branding.get(e) });
}

export function useBrandingCatalogue() {
  return useQuery({
    queryKey: keys.brandingCatalogue,
    queryFn: branding.catalogue,
    staleTime: Infinity,
  });
}

/** Public pages: a 404 is final (no retry). */
const noRetryOn404 = (count: number, error: unknown) =>
  !(error instanceof ApiProblem && (error.status === 404 || error.status === 429)) && count < 2;

export function usePublicIndex(token: string) {
  return useQuery({
    queryKey: keys.publicIndex(token),
    queryFn: () => publicPages.index(token),
    retry: noRetryOn404,
  });
}

export function usePublicGroup(token: string, group: string | null, subgroup: string | null) {
  return useQuery({
    queryKey: keys.publicGroup(token, group ?? "", subgroup),
    queryFn: () => publicPages.group(token, group ?? "", subgroup),
    enabled: group !== null,
    retry: noRetryOn404,
  });
}

export function useCreateTerm(e: string) {
  const client = useQueryClient();
  return useMutation<
    Awaited<ReturnType<typeof terms.create>>,
    ApiProblem,
    Parameters<typeof terms.create>[1]
  >({
    mutationFn: (body) => terms.create(e, body),
    onSuccess: () => void client.invalidateQueries({ queryKey: keys.terms(e) }),
  });
}

export function useDashboard(e: string, termId: string | null) {
  return useQuery({
    queryKey: keys.dashboard(e, termId ?? ""),
    queryFn: () => dashboard.read(e, termId ?? ""),
    enabled: termId !== null,
  });
}

export const scenariosQuery = (e: string, termId: string) =>
  queryOptions({
    queryKey: keys.scenarios(e, termId),
    queryFn: () => scenarios.list(e, termId),
  });

export function useScenarios(e: string, termId: string | null) {
  return useQuery({ ...scenariosQuery(e, termId ?? ""), enabled: termId !== null });
}

export const scenarioQuery = (e: string, termId: string, id: string) =>
  queryOptions({
    queryKey: keys.scenario(e, termId, id),
    queryFn: () => scenarios.get(e, termId, id),
  });

export function useScenario(e: string, termId: string, id: string | null) {
  return useQuery({ ...scenarioQuery(e, termId, id ?? ""), enabled: id !== null });
}

export const scenarioComparisonQuery = (e: string, termId: string, id: string) =>
  queryOptions({
    queryKey: [...keys.scenario(e, termId, id), "comparison"],
    queryFn: () => scenarios.comparison(e, termId, id),
  });

/** Polled while one of its solves is queued or running (the worker stores the result). */
export function useScenarioComparison(e: string, termId: string, id: string | null) {
  return useQuery({ ...scenarioComparisonQuery(e, termId, id ?? ""), enabled: id !== null });
}

function useInvalidateScenarios(e: string, termId: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: keys.scenarios(e, termId) }),
      client.invalidateQueries({ queryKey: keys.dashboard(e, termId) }),
    ]);
}

export function useCreateScenario(e: string, termId: string) {
  const invalidate = useInvalidateScenarios(e, termId);
  return useMutation<
    Awaited<ReturnType<typeof scenarios.create>>,
    ApiProblem,
    Parameters<typeof scenarios.create>[2]
  >({
    mutationFn: (body) => scenarios.create(e, termId, body),
    onSuccess: () => void invalidate(),
  });
}

export function useUpdateScenario(e: string, termId: string, id: string) {
  const client = useQueryClient();
  const invalidate = useInvalidateScenarios(e, termId);
  return useMutation<
    Awaited<ReturnType<typeof scenarios.update>>,
    ApiProblem,
    Parameters<typeof scenarios.update>[3]
  >({
    mutationFn: (body) => scenarios.update(e, termId, id, body),
    onSuccess: (data) => {
      client.setQueryData(keys.scenario(e, termId, id), data);
      void client.invalidateQueries({ queryKey: [...keys.scenario(e, termId, id), "comparison"] });
      void invalidate();
    },
  });
}

export function useDeleteScenario(e: string, termId: string) {
  const invalidate = useInvalidateScenarios(e, termId);
  return useMutation<void, ApiProblem, string>({
    mutationFn: async (id) => {
      await scenarios.remove(e, termId, id);
    },
    onSuccess: () => void invalidate(),
  });
}

export function useSolveScenario(e: string, termId: string, id: string) {
  const client = useQueryClient();
  const invalidate = useInvalidateScenarios(e, termId);
  return useMutation<
    Awaited<ReturnType<typeof scenarios.solve>>,
    ApiProblem,
    Parameters<typeof scenarios.solve>[3]
  >({
    mutationFn: (body) => scenarios.solve(e, termId, id, body),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: keys.scenario(e, termId, id) });
      void invalidate();
    },
  });
}

export function useVersions(e: string) {
  return useQuery({ queryKey: keys.versions(e), queryFn: () => versions.list(e) });
}

export function useVersion(e: string, id: string) {
  return useQuery({ queryKey: keys.version(e, id), queryFn: () => versions.get(e, id) });
}

export function useVersionAssignments(e: string, id: string) {
  return useQuery({
    queryKey: keys.versionAssignments(e, id),
    queryFn: () => versions.assignments(e, id),
  });
}

export const versionInstanceQuery = (e: string, id: string) =>
  queryOptions({
    queryKey: keys.versionInstance(e, id),
    queryFn: () => versions.instance(e, id),
  });

export function useVersionInstance(e: string, id: string | null) {
  return useQuery({ ...versionInstanceQuery(e, id ?? ""), enabled: id !== null });
}

export function useVersionEdits(e: string, id: string) {
  return useQuery({ queryKey: keys.versionEdits(e, id), queryFn: () => versions.edits(e, id) });
}

/** Changes of a version from `against` (a version id, or "published": the default). */
export function useVersionDiff(e: string, id: string, against = "published", enabled = true) {
  return useQuery({
    queryKey: keys.versionDiff(e, id, against),
    queryFn: () => versions.diff(e, id, against),
    enabled,
  });
}

/** After a change to versions: lists, details, diffs, all of them. */
function useInvalidateVersions(e: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: keys.versions(e) });
}

export function useCreateVersion(e: string) {
  const invalidate = useInvalidateVersions(e);
  return useMutation<
    Awaited<ReturnType<typeof versions.create>>,
    ApiProblem,
    Parameters<typeof versions.create>[1]
  >({
    mutationFn: (body) => versions.create(e, body),
    onSuccess: () => void invalidate(),
  });
}

export function usePublishVersion(e: string) {
  const invalidate = useInvalidateVersions(e);
  return useMutation<
    Awaited<ReturnType<typeof versions.publish>>,
    ApiProblem,
    { id: string; expected: string | null; confirm?: boolean }
  >({
    mutationFn: ({ id, expected, confirm }) => versions.publish(e, id, expected, confirm),
    onSettled: () => void invalidate(),
  });
}

export function useDeleteVersion(e: string) {
  const invalidate = useInvalidateVersions(e);
  return useMutation<unknown, ApiProblem, string>({
    mutationFn: (id) => versions.remove(e, id),
    onSuccess: () => void invalidate(),
  });
}

export function useEditVersion(e: string, id: string) {
  const invalidate = useInvalidateVersions(e);
  return useMutation<
    Awaited<ReturnType<typeof versions.edit>>,
    ApiProblem,
    Parameters<typeof versions.edit>[2]
  >({
    mutationFn: (body) => versions.edit(e, id, body),
    onSettled: () => void invalidate(),
  });
}

// --- natural-language constraints ------------------------------------------------------

const NLP_POLL_MS = 1500;

export function useInterpret(e: string) {
  const client = useQueryClient();
  return useMutation<
    Awaited<ReturnType<typeof nlp.interpret>>,
    ApiProblem,
    Parameters<typeof nlp.interpret>[1]
  >({
    mutationFn: (body) => nlp.interpret(e, body),
    onSuccess: (data) => client.setQueryData(keys.interpretation(e, data.id), data),
  });
}

/** An interpretation, read again while a language model works on it. */
export function useInterpretation(e: string, id: string | null) {
  return useQuery({
    queryKey: keys.interpretation(e, id ?? ""),
    queryFn: () => nlp.get(e, id!),
    enabled: id !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? NLP_POLL_MS : false;
    },
  });
}

export function useNlpDecisions(e: string) {
  return useMutation<
    Awaited<ReturnType<typeof nlp.decide>>,
    ApiProblem,
    { id: string; decisions: Parameters<typeof nlp.decide>[2]["decisions"] }
  >({ mutationFn: ({ id, decisions }) => nlp.decide(e, id, { decisions }) });
}

export function useNlpSettings(e: string, enabled = true) {
  return useQuery({
    queryKey: keys.nlpSettings(e),
    queryFn: () => nlp.settings(e),
    enabled,
  });
}

export function useUpdateNlpSettings(e: string) {
  const client = useQueryClient();
  return useMutation<
    Awaited<ReturnType<typeof nlp.updateSettings>>,
    ApiProblem,
    Parameters<typeof nlp.updateSettings>[1]
  >({
    mutationFn: (body) => nlp.updateSettings(e, body),
    onSuccess: (data) => client.setQueryData(keys.nlpSettings(e), data),
  });
}
