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

import type { RouteLocationRaw, Router } from 'vue-router'

/**
 * The app links to pages without their workspace (`/experiments/3`), and the auth middleware sends them on to
 * `/w/<slug>/...`. Left to that, every click is two navigations, and a link's prefetch loads the redirect's
 * component instead of the page's code. So a link is placed in the workspace (or the public link) of the page
 * as soon as the router reads it: `NuxtLink` gets the real href and prefetches the real page, `navigateTo` goes
 * there in one step. The middleware still sends on whatever reaches it unplaced.
 */
export default defineNuxtPlugin({
  name: 'scoped-links',
  setup() {
    const router = useRouter()

    const place = <T extends RouteLocationRaw>(to: T): T => {
      const from = router.currentRoute.value.path
      if (typeof to === 'string')
        return scopedPath(to, from) as T
      if (to && typeof to === 'object' && 'path' in to && typeof to.path === 'string') {
        return {
          ...to,
          path: scopedPath(to.path, from),
        }
      }
      return to
    }

    const { resolve, push, replace } = router
    router.resolve = ((to: RouteLocationRaw, current?: Parameters<Router['resolve']>[1]) =>
      resolve(place(to), current)) as Router['resolve']
    router.push = to => push(place(to))
    router.replace = to => replace(place(to))
  },
})
