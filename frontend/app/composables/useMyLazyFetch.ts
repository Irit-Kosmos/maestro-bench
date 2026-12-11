// MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
// Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
// Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published
// by the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.
//
// SPDX-License-Identifier: AGPL-3.0-or-later

/**
 * `useLazyFetch` through the app's API client, stale-while-revalidate.
 *
 * A page you come back to shows at once what it showed last time, then reads it again in the background:
 * without this, every visit starts empty, behind a spinner, until the whole list has come back. Only the
 * first fetch of a key takes what is kept: `refresh()` (after a change, a run that ended) always asks the API.
 * What is kept belongs to one workspace or one public link: `cache-scope.client.ts` clears it when that changes.
 */
type LazyFetchRequest = Parameters<typeof useLazyFetch>[0]
type LazyFetchOptions = Exclude<Parameters<typeof useLazyFetch>[1], string>

// `useLazyFetch` is overloaded: its parameters can't be inferred from its type, so they are typed here
export const useMyLazyFetch = ((request: LazyFetchRequest, opts?: LazyFetchOptions) => {
  const nuxtApp = useNuxtApp()
  const asyncData = useLazyFetch(request, {
    // `$api` knows the backend's URL, sends the session cookie and the CSRF token
    $fetch: nuxtApp.$api,
    // A custom `getCachedData` also keeps the data once no component uses it any more
    getCachedData: (key, app, ctx) => ctx.cause === 'initial'
      ? app.payload.data[key] ?? undefined
      : undefined,
    ...opts,
  } as Parameters<typeof useLazyFetch>[1])

  // Shown from the cache: check it is still true. Several components asking at once share one request
  if (opts?.immediate !== false && asyncData.data.value != null)
    asyncData.refresh({ dedupe: 'defer' })
  return asyncData
}) as typeof useLazyFetch
