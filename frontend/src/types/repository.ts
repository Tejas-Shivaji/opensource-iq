export interface RepositoryOverview {
  snapshot_at?: string;
  full_name: string;
  description: string | null;
  html_url: string;
  stargazers_count: number;
  open_issues_count: number;
  forks_count: number;
  default_branch: string;
  language: string | null;
  updated_at: string;
}

export interface IssueLabel {
  name: string;
  color: string | null;
}

export interface RepositoryIssue {
  number: number;
  title: string;
  html_url: string;
  state: string;
  comments: number;
  created_at: string;
  updated_at: string;
  labels: IssueLabel[];
  body?: string | null;
}

export interface IssueSnapshot {
  repository_full_name: string;
  synced_at: string;
  stale: boolean;
  issues: RepositoryIssue[];
}
