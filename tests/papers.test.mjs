import test from 'node:test';
import assert from 'node:assert/strict';
import { beijingDay, indexPapers, selectPapers } from '../lib/papers.ts';

const today = beijingDay(Date.parse('2026-12-18T16:00:01Z'));
const filters = { today, sort: 'recent', timeRange: 'all', journal: 'all', section: '', topic: 'all', query: '', saved: null };
const paper = (id, date, score, extra = {}) => ({
  id, title: 'Gene regulation', doi: '10.0000/' + id, journal: 'Cell', first_author: 'Zhou',
  abstract: '', published_date: date, score, ...extra,
});
const ids = (papers, overrides = {}) =>
  selectPapers(indexPapers(papers, today), { ...filters, ...overrides }).map(({ paper }) => paper.id);

test('recent and relevant beats a stale perfect match and unrelated new work', () => {
  const input = [paper(1, '2026-10-10', 100), paper(2, '2026-12-17', 45), paper(3, '2026-12-19', 0)];
  assert.deepEqual(ids(input), [2, 3, 1]);
  assert.deepEqual(ids(input, { sort: 'newest' }), [3, 2, 1]);
  assert.deepEqual(ids(input, { sort: 'score' }), [1, 2, 3]);
});

test('seven Beijing calendar dates include today and exclude future or unknown dates', () => {
  const input = [paper(1, '2026-12-13', 50), paper(2, '2026-12-12', 100),
    paper(3, '2027-05-01', 100), paper(4, '', 100)];
  assert.deepEqual(ids(input, { timeRange: '7' }), [1]);
  assert.equal(ids(input, { sort: 'newest' })[0], 1);
});

test('Cell membership is independent of date, subject and DOI searches', () => {
  const input = [paper(1, '2026-10-01', 50, { cell_current: '2026-12-19', evolution: true }),
    paper(2, '2026-12-16', 90, { cell_online: '2026-12-19' })];
  assert.deepEqual(ids(input, { section: 'cell_current', topic: 'evolution', query: 'gene\nregulation' }), [1]);
  assert.deepEqual(ids(input, { section: 'cell_online', query: 'https://doi.org/10.0000/2' }), [2]);
  assert.deepEqual(ids(input, { section: 'cell_current', timeRange: '7' }), []);
});

test('eLife versions collapse in the list, while exact saved versions remain available', () => {
  const input = [paper(1, '2026-11-01', 60, { doi: '10.7554/eLife.106224.4' }),
    paper(2, '2026-11-10', 60, { doi: '10.7554/elife.106224' })];
  assert.deepEqual(ids(input), [2]);
  assert.deepEqual(ids(input, { saved: new Set(['10.7554/elife.106224.4']) }), [1]);
  assert.deepEqual(ids(input, { query: '10.7554/elife.106224.4' }), [1]);
});
