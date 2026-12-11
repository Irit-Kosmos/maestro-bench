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
 * What `useMyLazyFetch` keeps is keyed by the API path the page asks for (`/experiments`), not by where it is
 * asked from. Behind a public link and in a workspace, the same path names other things: when the page moves
 * from one to the other, forget everything. (Another workspace reloads the app, see `auth.global.ts`.)
 */
export default defineNuxtPlugin(() => {
  // Paths outside both (`/login`, `/w`, or `/experiments` on its way to its workspace) change nothing
  const scopeOf = (path: string) => {
    const token = shareOfPath(path)
    if (token)
      return `s:${token}`
    const slug = workspaceOfPath(path)
    return slug
      ? `w:${slug}`
      : null
  }
  let current: string | null = null
  useRouter().beforeEach((to) => {
    const scope = scopeOf(to.path)
    if (!scope || scope === current)
      return
    if (current)
      clearNuxtData()
    current = scope
  })
})
