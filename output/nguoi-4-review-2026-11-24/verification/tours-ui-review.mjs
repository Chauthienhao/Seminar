// Run from the repository root: node output/nguoi-4-review-2026-11-24/verification/tours-ui-review.mjs
// This review harness executes the exact toggleExpand handler from current source.
// API requests, React state setters, and render-state checks are modeled.
// It verifies current defects; it is not a mounted React/browser or regression test.
import fs from 'node:fs'
import path from 'node:path'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'

const sourcePath = 'src/pages/ToursCollections.jsx'
const sourceBytes = fs.readFileSync(sourcePath)
const source = sourceBytes.toString('utf8').replaceAll('\r\n', '\n')
const match = source.match(/const toggleExpand = async \(tourId\) => \{([\s\S]*?)\n  \}\n\n  return/)
assert.ok(match, 'Find the actual handler in current source')
const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor
const execute = new AsyncFunction('tourId', 'expandedId', 'stopsByTour', 'lang', 'api', 'setExpandedId', 'setStopsByTour', 'setLoadingStops', match[1])
const observations = []

function harness(api) {
  const state = { expandedId: null, stopsByTour: {}, loadingStops: null }
  const run = (id) => execute(id, state.expandedId, state.stopsByTour, 'vi', api,
    (value) => { state.expandedId = value },
    (updater) => { state.stopsByTour = updater(state.stopsByTour) },
    (value) => { state.loadingStops = value })
  return { state, run }
}

{
  let calls = 0
  const { state, run } = harness({ getTour: async () => { calls++; throw new Error('simulated offline') } })
  await run('tour1')
  await run('tour1') // collapse
  await run('tour1') // reopen
  assert.equal(calls, 1)
  assert.deepEqual(state.stopsByTour.tour1, [])
  observations.push({ case: 'Failed first open, collapse, reopen: no retry', calls, state })
}

{
  const pending = {}
  const { state, run } = harness({ getTour: (id) => new Promise((resolve) => { pending[id] = resolve }) })
  const a = run('A')
  const b = run('B')
  pending.A({ stops: [{ step_order: 1, poi: { id: 'p' } }] })
  await a
  // Same no-stops condition as ToursCollections.jsx:139, with currently expanded B.
  const bShowsEmpty = state.expandedId === 'B' && state.loadingStops !== 'B' && (state.stopsByTour.B?.length ?? 0) === 0
  assert.equal(bShowsEmpty, true)
  observations.push({ case: 'A completes while B remains pending: B meets no-stops render condition', bShowsEmpty, state: structuredClone(state) })
  pending.B({ stops: [] })
  await b
}

{
  const requests = []
  const { state, run } = harness({ getTour: () => new Promise((resolve, reject) => requests.push({ resolve, reject })) })
  const first = run('tour1')
  await run('tour1') // collapse while the first request is pending
  const second = run('tour1') // reopen: starts another request
  requests[1].resolve({ stops: [{ step_order: 1, poi: { id: 'p' } }] })
  await second
  assert.equal(state.stopsByTour.tour1.length, 1)
  requests[0].reject(new Error('first request failed late'))
  await first
  assert.equal(requests.length, 2)
  assert.deepEqual(state.stopsByTour.tour1, [])
  observations.push({ case: 'Late failed old request overwrites successful newer cache', requests: requests.length, state })
}

const result = {
  reviewDate: '2026-11-24',
  sourcePath,
  sourceSha256: createHash('sha256').update(sourceBytes).digest('hex'),
  method: 'Actual source handler with modeled React state/API; render conditions evaluated without mounting React; no real network requests',
  observations,
}
fs.writeFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), 'results.json'), JSON.stringify(result, null, 2) + '\n')
console.log(JSON.stringify(result, null, 2))
