'use client';

import { useEffect, useMemo, useState } from 'react';
import { ArrowDownWideNarrow, Bookmark, ExternalLink, Search, X } from 'lucide-react';
import {
  beijingDay, indexPapers, selectPapers, sortLabels, topicLabels,
  type CellSection, type Paper, type SortOrder, type TimeRange, type Topic,
} from '@/lib/papers';

const cellLabels = { cell_online: 'Online Now', cell_current: 'Current Issue' };
const sections = Object.keys(cellLabels) as CellSection[];
const savedKey = 'paper-radar-bookmarks';
const pageSize = 30;

function Abstract({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  if (!text) return null;
  const long = text.length > 300;
  return (
    <p className="abstract">
      {long && !open ? `${text.slice(0, 297).trim()}…` : text.length >= 1500 ? `${text}…` : text}
      {long && (
        <button className="text-button" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? '收起' : '展开摘要'}
        </button>
      )}
    </p>
  );
}

export default function Home() {
  const [papers, setPapers] = useState<Paper[]>([]);
  const [query, setQuery] = useState('');
  const [journal, setJournal] = useState('all');
  const [section, setSection] = useState<CellSection | ''>('');
  const [topic, setTopic] = useState<Topic>('all');
  const [timeRange, setTimeRange] = useState<TimeRange>('all');
  const [sort, setSort] = useState<SortOrder>('recent');
  const [bookmarksOnly, setBookmarksOnly] = useState(false);
  const [saved, setSaved] = useState<string[]>([]);
  const [visibleCount, setVisibleCount] = useState(pageSize);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  const [today, setToday] = useState(() => beijingDay());
  const [attempt, retry] = useState(0);

  useEffect(() => {
    const basePath = process.env.NEXT_PUBLIC_BASE_PATH || '';
    const controller = new AbortController();
    let lastLoad = 0;
    async function load() {
      if (lastLoad && (document.hidden || Date.now() - lastLoad < 30 * 60 * 1000)) return;
      lastLoad = Date.now();
      setToday(beijingDay());
      try {
        const response = await fetch(`${basePath}/papers.json`, { cache: 'no-cache', signal: controller.signal });
        if (!response.ok) throw new Error('文献数据载入失败');
        const data: Paper[] = await response.json();
        if (!Array.isArray(data) || !data.length) throw new Error('文献库为空');
        setPapers(data);
        setLoadFailed(false);
      } catch {
        if (!controller.signal.aborted) setLoadFailed(true);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void load();
    document.addEventListener('visibilitychange', load);
    return () => {
      controller.abort();
      document.removeEventListener('visibilitychange', load);
    };
  }, [attempt]);

  useEffect(() => {
    function readSaved() {
      try {
        const data = JSON.parse(localStorage.getItem(savedKey) || '[]');
        if (Array.isArray(data)) setSaved([...new Set<string>(data.map((id) => id.toLowerCase()))]);
      } catch {
        setSaveFailed(true);
      }
    }
    readSaved();
    window.addEventListener('storage', readSaved);
    return () => window.removeEventListener('storage', readSaved);
  }, []);

  const entries = useMemo(() => indexPapers(papers, today), [papers, today]);
  const savedSet = useMemo(() => new Set(saved), [saved]);
  const journals = useMemo(() => [...new Set(papers.map((p) => p.journal))].sort(), [papers]);
  const cell = useMemo(() => ({
    cell_online: papers.filter((p) => p.cell_online),
    cell_current: papers.filter((p) => p.cell_current),
  }), [papers]);
  const issue = cell.cell_current[0];
  const stats = useMemo(() => ({
    total: new Set(entries.map((p) => p.work)).size,
    recent: new Set(entries.filter((p) => p.day > today - 7).map((p) => p.work)).size,
    latest: entries.reduce((latest, { paper, day }) =>
      day !== -Infinity && paper.published_date > latest ? paper.published_date : latest, ''),
  }), [entries, today]);
  const filtered = useMemo(() => selectPapers(entries, {
    query, journal, topic, timeRange, sort, section, today, saved: bookmarksOnly ? savedSet : null,
  }), [entries, query, journal, topic, timeRange, sort, section, today, bookmarksOnly, savedSet]);

  useEffect(() => {
    setVisibleCount(pageSize);
  }, [query, journal, topic, timeRange, section, sort, bookmarksOnly]);

  function toggleSaved(doi: string) {
    const next = savedSet.has(doi) ? saved.filter((item) => item !== doi) : [...saved, doi];
    try {
      localStorage.setItem(savedKey, JSON.stringify(next));
      setSaved(next);
      setSaveFailed(false);
    } catch {
      setSaveFailed(true);
    }
  }

  function clearFilters() {
    setQuery('');
    setJournal('all');
    setSection('');
    setTopic('all');
    setTimeRange('all');
    setBookmarksOnly(false);
  }

  const hasNarrowing = query || topic !== 'all' || timeRange !== 'all' || bookmarksOnly;
  const hasFilters = hasNarrowing || journal !== 'all';
  const heading = bookmarksOnly ? '我的收藏' : section ? `Cell · ${cellLabels[section]}`
    : topic !== 'all' ? topicLabels[topic] : journal !== 'all' ? journal : query ? '搜索结果' : '全部文献';
  const checked = section && cell[section][0]?.[section];

  return (
    <main>
      <header className="hero">
        <nav className="nav-shell" aria-label="主导航">
          <a className="brand" href="#top" aria-label="文献雷达首页">
            <span className="brand-mark">R</span>
            <span>文献雷达</span>
          </a>
          <button
            className={`saved-button ${bookmarksOnly ? 'active' : ''}`}
            aria-pressed={bookmarksOnly}
            onClick={() => setBookmarksOnly((value) => !value)}
          >
            <Bookmark size={16} fill={bookmarksOnly ? 'currentColor' : 'none'} />
            我的收藏 <span>{saved.length}</span>
          </button>
        </nav>

        <div className="hero-content" id="top">
          <p className="eyebrow">REGENERATIVE BIOLOGY LITERATURE RADAR</p>
          <h1>文献推送</h1>
          <p className="hero-copy">
            聚合再生生物学、软骨发育、基因调控与进化生物学文献，优先推荐近期发表的相关论文。
          </p>

          <div className="search-box">
            <Search size={20} aria-hidden="true" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onPaste={(event) => {
                const text = event.clipboardData.getData('text');
                if (!/[\r\n]/.test(text)) return;
                event.preventDefault();
                const input = event.currentTarget;
                setQuery(query.slice(0, input.selectionStart ?? 0) + text.replace(/\s+/g, ' ').trim()
                  + query.slice(input.selectionEnd ?? query.length));
              }}
              placeholder="搜索标题、摘要、作者或 DOI…"
              aria-label="搜索文献"
            />
            {query && (
              <button className="icon-button" onClick={() => setQuery('')} aria-label="清空搜索">
                <X size={17} />
              </button>
            )}
          </div>

          <div className="stats" aria-label="文献库统计">
            <span><strong>{loading ? '…' : stats.total}</strong> 篇文献</span>
            <span><strong>{loading ? '…' : journals.length}</strong> 本期刊</span>
            <span>近 7 天 <strong>{loading ? '…' : stats.recent}</strong> 篇</span>
            {stats.latest && <span>最新文献 <strong>{stats.latest}</strong></span>}
          </div>
        </div>
      </header>

      <section className="library" aria-label="文献列表">
        <div className="filter-row">
          <div className="topic-tabs" aria-label="主题筛选">
            {(Object.keys(topicLabels) as Topic[]).map((item) => (
              <button
                key={item}
                className={topic === item ? 'active' : ''}
                aria-pressed={topic === item}
                onClick={() => setTopic(item)}
              >
                {topicLabels[item]}
              </button>
            ))}
          </div>
          <div className="select-controls">
            <select value={timeRange} onChange={(event) => setTimeRange(event.target.value as TimeRange)} aria-label="发表时间筛选">
              <option value="all">全部时间</option>
              <option value="7">近 7 天</option>
              <option value="30">近 30 天</option>
              <option value="90">近 90 天</option>
              <option value="365">近 1 年</option>
            </select>
            <select value={section || journal} onChange={(event) => {
              const choice = event.target.value;
              const selectedSection = sections.find((s) => s === choice);
              setSection(selectedSection || '');
              setJournal(selectedSection ? 'Cell' : choice);
            }} aria-label="期刊筛选">
              <option value="all">全部期刊</option>
              {sections.map((s) => <option key={s} value={s}>Cell · {cellLabels[s]}</option>)}
              {journals.map((item) => <option key={item}>{item}</option>)}
            </select>
          </div>
        </div>

        <div className="cell-row" role="group" aria-label="Cell 栏目">
          <strong>Cell</strong>
          {sections.map((s) => (
            <button key={s} aria-pressed={section === s} onClick={() => {
              setSection(section === s ? '' : s);
              setJournal(section === s ? 'all' : 'Cell');
            }}>
              {cellLabels[s]} <span>{loading ? '…' : cell[s].length}</span>
            </button>
          ))}
          {issue && <span className="issue">{issue.issue} · {issue.issue_date}</span>}
          {hasFilters && <button className="clear" onClick={clearFilters}><X size={14} /> 清除筛选</button>}
        </div>

        <div className="result-heading">
          <div>
            <h2>{heading}</h2>
            <span className="count" aria-live="polite">{loading ? '载入中…' : `${filtered.length} 篇`}</span>
          </div>
          <label className="sort">
            <ArrowDownWideNarrow size={16} aria-hidden="true" />
            <select value={sort} onChange={(event) => setSort(event.target.value as SortOrder)} aria-label="排序方式">
              {(Object.keys(sortLabels) as SortOrder[]).map((s) =>
                <option key={s} value={s}>{sortLabels[s]}</option>)}
            </select>
          </label>
        </div>
        {section && checked && (
          <p className="sync-note">
            栏目同步于 {checked} · 按首次发表日期筛选
            {section === 'cell_current' && '，部分文章早于本期上线'}
          </p>
        )}
        {saveFailed && <p role="alert">当前浏览器无法读写收藏，请检查本网站的存储权限。</p>}
        {loadFailed && (
          <div className="empty-state" role="alert">
            <p>{papers.length ? '更新失败，已保留上次载入的文献。' : '未能载入文献库，请检查网络后重试。'}</p>
            <button onClick={() => { setLoading(!papers.length); retry(attempt + 1); }}>重新加载</button>
          </div>
        )}
        {loading ? (
          <div className="empty-state">正在载入文献库…</div>
        ) : loadFailed && !papers.length ? null : filtered.length === 0 ? (
          <div className="empty-state">
            <h3>没有找到匹配的文献</h3>
            <p>{section && hasNarrowing ? '当前条件缩小了栏目范围，可以查看栏目内的全部文章。' : '可以换一个关键词，或清除当前筛选条件。'}</p>
            {section && hasNarrowing && <button onClick={() => {
              clearFilters();
              setSection(section);
              setJournal('Cell');
            }}>查看栏目全部 {cell[section].length} 篇</button>}
            <button onClick={clearFilters}>清除筛选</button>
          </div>
        ) : (
          <div className="paper-list">
            {filtered.slice(0, visibleCount).map(({ paper, doi, day }) => {
              const isSaved = savedSet.has(doi);
              return (
                <article className={`paper-card ${paper.score >= 55 ? 'high-score' : ''}`} key={doi}>
                  <div className="paper-main">
                    <div className="paper-labels">
                      <span className="journal">{paper.journal}</span>
                      {sections.map((s) => paper[s] && <span className="section-tag" key={s}>{cellLabels[s]}</span>)}
                      {paper.article_type && <span className="article-type">{paper.article_type}</span>}
                      {paper.score >= 55 && <span className="recommended">重点推荐</span>}
                      <time className={day > today - 7 ? 'fresh' : ''} dateTime={paper.published_date}>
                        {day === -Infinity ? '日期待补充' :
                          `${paper.date_source === 'indexed' ? '索引收录 ' : ''}${paper.published_date}`}
                      </time>
                    </div>
                    <h3>
                      <a href={paper.url} target="_blank" rel="noreferrer">
                        {paper.title} <ExternalLink size={15} aria-hidden="true" />
                      </a>
                    </h3>
                    <Abstract text={paper.abstract} />
                    <div className="paper-meta">
                      <span>{paper.first_author || '作者信息待补充'}</span>
                      {paper.issue && <span>{paper.issue} · {paper.issue_date}</span>}
                      <span>{paper.doi}</span>
                    </div>
                    {paper.reason && <p className="reason">相关线索 · {paper.reason.replace(/^关键词：/, '')}</p>}
                  </div>
                  <aside className="paper-actions">
                    <div className="score-ring" aria-label={`相关度 ${paper.score} 分`}>
                      <strong>{paper.score}</strong>
                      <span>相关度</span>
                    </div>
                    <button
                      className={`bookmark-button ${isSaved ? 'active' : ''}`}
                      onClick={() => toggleSaved(doi)}
                      aria-pressed={isSaved}
                      aria-label={isSaved ? '取消收藏' : '收藏文献'}
                    >
                      <Bookmark size={18} fill={isSaved ? 'currentColor' : 'none'} />
                      {isSaved ? '已收藏' : '收藏'}
                    </button>
                  </aside>
                </article>
              );
            })}
          </div>
        )}

        {visibleCount < filtered.length && (
          <button className="load-more" onClick={() => setVisibleCount((count) => count + pageSize)}>
            再显示 {Math.min(pageSize, filtered.length - visibleCount)} 篇
          </button>
        )}
      </section>

      <footer>
        <div><strong>文献雷达</strong><span>为闲暇阅读留一条更短的路径。</span></div>
        <p>数据来自 Crossref、Cell Press 和 PubMed · 收藏仅保存在当前浏览器</p>
      </footer>
    </main>
  );
}
