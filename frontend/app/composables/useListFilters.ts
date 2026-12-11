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

import type { MaybeRefOrGetter, Ref } from 'vue'
import type { FilterSpec, FilterState } from '~/utils/filters'
import { refDebounced } from '@vueuse/core'
import { buildFilterDefinitions, emptyFilterState, hasActiveFilters, matchesSpecs, matchesTerms, searchTerms } from '~/utils/filters'

/**
 * Search and filters of a list, in the shape `BaseListToolbar` expects.
 * The options of each filter are found in the items and counted, whatever the other filters say.
 * `searchText` returns everything about an item a search can match; every word must be found in it.
 * The state of the filters can be handed in, so the caller can seed it, persist it or read it.
 */
export function useListFilters<T>(
  source: MaybeRefOrGetter<readonly T[] | null | undefined>,
  specs: MaybeRefOrGetter<readonly FilterSpec<T>[]>,
  searchText: (item: T) => string,
  filters: Ref<FilterState> = ref({}),
) {
  const search = shallowRef('')
  // The list follows the box once typing pauses: a long list is not filtered again on every key
  const appliedSearch = refDebounced(search, 120)

  const items = computed(() => toValue(source) ?? [])
  const definitions = computed(() => buildFilterDefinitions(items.value, toValue(specs)))

  // What a search reads of each item, worked out once per list rather than once per key typed. Only read while
  // something is searched
  const texts = computed(() => new Map(items.value.map(item => [
    item,
    searchText(item).toLowerCase(),
  ])))

  const filtered = computed(() => {
    const terms = searchTerms(appliedSearch.value)
    const active = toValue(specs)
    const state = filters.value
    const anyFilter = hasActiveFilters(state)
    if (!terms.length && !anyFilter)
      return items.value
    return items.value.filter(item => (!anyFilter || matchesSpecs(item, active, state))
      && (!terms.length || matchesTerms(texts.value.get(item) ?? '', terms)))
  })

  const hasFilters = computed(() => !!search.value.trim() || hasActiveFilters(filters.value))

  function clear() {
    search.value = ''
    filters.value = emptyFilterState(definitions.value)
  }

  return {
    search,
    filters,
    definitions,
    filtered,
    hasFilters,
    clear,
  }
}
