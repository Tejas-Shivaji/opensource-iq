import type { RepositoryIssue } from './repository';

export interface IssueRef { owner: string; repo: string; number: number }
export interface ExploredIssue {
  issue: RepositoryIssue;
  suitability: { kind: 'explicit_label' | 'appears_approachable' | 'unspecified'; reasons: string[] };
}
export interface ExplorerResponse { issues: ExploredIssue[]; state: string; limit: number; stale?: boolean; synced_at?: string | null }
export interface Evidence { id: string; path: string; source_url: string; excerpt: string; reason?: string | null }
export interface ContributionPlan {
  issue: IssueRef; issue_title: string; issue_url: string; context_note: string;
  draft: {
    summary: string; explanation: string; concepts: string[]; evidence_ids: string[];
    steps: string[]; tests: string[]; risks: string[]; questions: string[];
  };
  evidence: Evidence[];
}
export interface PRReport {
  title: string | null; source_url: string | null; linked_issues: number[];
  checks: { name: string; status: 'present' | 'missing' | 'unknown'; explanation: string }[];
  suggestions: string[]; limitations: string[];
  changed_files?: string[]; files_complete?: boolean;
}
export type Progress = 'saved' | 'in_progress' | 'done';
export interface WorkspaceEntry {
  id: number; kind: 'issue' | 'plan'; issue: IssueRef; title: string; source_url: string;
  plan: ContributionPlan | null; progress: Progress; created_at: string;
}
