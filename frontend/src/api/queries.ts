"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { ApiProblem, ValidationReport } from "./client";
import {
  auth,
  entityEndpoints,
  members,
  establishments,
  instance,
  settings,
  subjectColours,
  solves,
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
