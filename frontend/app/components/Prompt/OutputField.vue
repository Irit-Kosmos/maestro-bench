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
import type { OutputFormat } from '~/utils/outputSchema'

const emit = defineEmits<{
  /** What keeps the output from being saved, null when nothing does */
  issue: [issue: string | null]
}>()
// What the model answers with: text, any JSON object, or JSON with the fields of a schema
const format = defineModel<OutputFormat>('format', { required: true })
const schema = defineModel<string>('schema', { required: true })

const hint = computed(() => OUTPUT_FORMATS.find(f => f.value === format.value)?.hint)

// Only the schema can be wrong; leaving it says so at once
watch(format, (value) => {
  if (value !== 'schema')
    emit('issue', null)
}, { immediate: true })
</script>

<template>
  <section aria-labelledby="output-format-label" class="flex flex-col gap-2">
    <div class="flex items-center justify-between gap-3">
      <h3 id="output-format-label" class="text-sm font-medium text-highlighted">
        Output
      </h3>
      <BaseSegmented v-model="format" :items="OUTPUT_FORMATS" label="What the model answers with" />
    </div>
    <p class="text-xs text-muted">
      {{ hint }}
    </p>
    <PromptOutputSchemaEditor
      v-if="format === 'schema'"
      v-model="schema"
      class="mt-1"
      @issue="(issue: string | null) => emit('issue', issue)"
    />
  </section>
</template>
