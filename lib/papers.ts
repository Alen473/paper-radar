export type Paper = {
  id: number;
  doi: string;
  journal: string;
  title: string;
  abstract: string;
  first_author: string;
  published_date: string;
  date_source?: string;
  url: string;
  score: number;
  reason: string;
  evolution?: boolean;
  cell_online?: string;
  cell_current?: string;
  article_type?: string;
  issue?: string;
  issue_date?: string;
};

export const sortLabels = { recent: '近期相关', newest: '最新发表', score: '相关度最高' };
export type SortOrder = keyof typeof sortLabels;
export type CellSection = 'cell_online' | 'cell_current';
export type TimeRange = 'all' | '7' | '30' | '90' | '365';
export type Topic = 'all' | 'cartilage' | 'regeneration' | 'regulation' | 'evolution';

export const topicLabels: Record<Topic, string> = {
  all: '全部主题',
  cartilage: '软骨发育 / 再生',
  regeneration: '组织再生',
  regulation: '基因调控',
  evolution: '进化生物学',
};

const topicPatterns = {
  cartilage: /\b(?:cartilage|chondrogen|chondrocyte|chondral|osteochondral|endochondral|growth plate|perichondrium|sox9|col2a1|aggrecan|acan\b|gdf5|prg4)/,
  regeneration: /\b(?:regenerat|blastema|wound|fibroblast|appendage|limb|axolotl|zebrafish|repair)/,
  regulation: /\b(?:enhancer|cis-regulat|chromatin|multiome|(?:sc|sn)?atac|scrna|single[ -]cell|hi-c\b|micro-c\b|3d genome|crispr|gene regulation)/,
};

const dayMs = 86400000;

export function beijingDay(now = Date.now()) {
  return Math.floor((now + 8 * 3600000) / dayMs);
}

export function searchText(value: string) {
  return value.toLowerCase().replace(/https?:\/\/(?:dx\.)?doi\.org\//g, '')
    .replace(/[‐‑–−]/g, '-').replace(/\s+/g, ' ').trim();
}

export function indexPapers(papers: Paper[], today: number) {
  return papers.map((paper) => {
    const parsed = Date.parse(paper.published_date) / dayMs;
    const day = Number.isFinite(parsed) && parsed <= today ? parsed : -Infinity;
    const text = searchText(`${paper.title} ${paper.abstract}`);
    const doi = paper.doi.toLowerCase();
    // A relevance boost of at most 12.34 days keeps the front page moving.
    const bonus = paper.score > 0 ? 2 + 4 * Math.log2(1 + paper.score / 20) : 0;
    return {
      paper, day, priority: day + bonus, doi,
      work: doi.replace(/^(10\.7554\/elife\.\d+)\.\d+$/, '$1'),
      text, search: `${text} ${searchText(paper.first_author)} ${doi}`,
    };
  });
}

type Entry = ReturnType<typeof indexPapers>[number];

export function selectPapers(entries: Entry[], filters: {
  query: string; journal: string; topic: Topic; timeRange: TimeRange; sort: SortOrder;
  section: CellSection | ''; today: number; saved: Set<string> | null;
}) {
  const { journal, topic, timeRange, sort, section, today, saved } = filters;
  const query = searchText(filters.query);
  const cutoff = timeRange === 'all' ? -Infinity : today - Number(timeRange) + 1;
  const matches = entries.filter(({ paper, day, doi, text, search }) => {
    if (day < cutoff || (saved && !saved.has(doi))) return false;
    if (section ? !paper[section] : journal !== 'all' && paper.journal !== journal) return false;
    if (topic === 'evolution' && !paper.evolution) return false;
    if (topic !== 'all' && topic !== 'evolution' && !topicPatterns[topic].test(text)) return false;
    return !query || search.includes(query);
  });
  matches.sort((a, b) =>
    (sort === 'recent' ? b.priority - a.priority : 0) ||
    (sort === 'score' ? b.paper.score - a.paper.score : 0) ||
    b.day - a.day || b.paper.score - a.paper.score || b.paper.id - a.paper.id,
  );
  // Keep every bookmarked DOI accessible even when eLife has multiple versions.
  if (saved) return matches;
  const seen = new Set<string>();
  return matches.filter(({ work }) => {
    if (seen.has(work)) return false;
    seen.add(work);
    return true;
  });
}
