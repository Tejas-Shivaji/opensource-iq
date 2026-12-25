export interface RepositoryDocument {
  path: string;
  content: string;
  source_url: string;
}

export interface IntelligenceResources {
  readme: { document: RepositoryDocument | null };
  'contribution-guide': { guides: RepositoryDocument[]; tree_truncated: boolean; results_limited: boolean };
  tree: {
    branch: string;
    truncated: boolean;
    entries: { path: string; type: 'tree' | 'blob'; source_url: string }[];
  };
  languages: { total_bytes: number; languages: { name: string; bytes: number; percentage: number }[] };
  setup: {
    instructions: {
      category: 'prerequisites' | 'installation' | 'build' | 'tests';
      text: string;
      source_path: string;
      source_url: string;
    }[];
    sources: string[];
    discovery_limited: boolean;
    extraction_limited: boolean;
  };
}
