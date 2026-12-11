<!--
  MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
  Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
  Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)

  This program is free software: you can redistribute it and/or modify
  it under the terms of the GNU Affero General Public License as published
  by the Free Software Foundation, either version 3 of the License, or
  (at your option) any later version.

  This program is distributed in the hope that it will be useful,
  but WITHOUT ANY WARRANTY; without even the implied warranty of
  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  GNU Affero General Public License for more details.

  You should have received a copy of the GNU Affero General Public License
  along with this program.  If not, see <https://www.gnu.org/licenses/>.

  SPDX-License-Identifier: AGPL-3.0-or-later
-->
<script setup lang="ts">
import type { JsonObject } from '~/types'
import type { OutputFormat } from '~/utils/outputSchema'

// What a version's model answers with, read-only: the fields of its schema as a tree,
// or the schema as JSON when fields cannot show it
const props = defineProps<{
  format: OutputFormat
  schema: JsonObject | null
}>()

const fields = computed(() => props.schema
  ? schemaToFields(props.schema)
  : null)
const json = computed(() => props.schema
  ? formatSchema(props.schema)
  : '')
const label = computed(() => OUTPUT_FORMATS.find(f => f.value === props.format)?.label)
</script>

<template>
  <section>
    <div class="mb-1.5 flex h-6 items-center justify-between gap-2">
      <h3 class="flex items-center gap-2 text-xs font-medium text-muted">
        Output
        <UBadge :label="label" color="neutral" variant="subtle" size="sm" />
      </h3>
      <UICopyButton v-if="schema" :text="json" label="schema" />
    </div>

    <p v-if="format === 'json'" class="text-sm text-toned">
      A JSON object, of any shape.
    </p>
    <ul v-else-if="fields" class="divide-y divide-default rounded-md border border-default text-sm" aria-label="Fields of the answer">
      <li
        v-for="field in fields"
        :key="field.key"
        class="flex min-w-0 items-baseline gap-2 px-3 py-1.5"
        :style="{ paddingInlineStart: `${0.75 + field.depth * 1.25}rem` }"
      >
        <span class="shrink-0 font-mono text-xs text-highlighted">{{ field.name }}</span>
        <span class="shrink-0 font-mono text-xs text-muted">
          {{ field.type === 'enum' ? `one of ${field.values}` : fieldTypeLabel(field) }}
        </span>
        <span v-if="field.optional" class="shrink-0 text-xs text-dimmed">optional</span>
        <span v-if="field.description" class="min-w-0 truncate text-xs text-toned" :title="field.description">{{ field.description }}</span>
      </li>
    </ul>
    <pre
      v-else-if="schema"
      class="max-h-96 overflow-auto rounded-md border border-default bg-muted/50 px-3 py-2.5 font-mono text-xs leading-relaxed text-highlighted"
    >{{ json }}</pre>
  </section>
</template>
