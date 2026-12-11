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
import type { Batch, Model } from '~/types'

const route = useRoute()
const batchId = computed(() => Number.parseInt(route.params.id as string))

const { ok, fail } = useStandardToast()
const { cancelBatch, rerunBatch, deleteBatch } = useBatches()
const { formatDate } = useUIHelpers()
const { canEdit } = useCurrentWorkspace()
const { isShared } = useShare()
const { downloadBatch, downloadingZip } = useResultsDownload()

const { data: batch, pending, error, refresh } = await useMyLazyFetch<Batch>(() => `/batches/${batchId.value}`)

// Model values only carry an id and a name: the catalogue says whose they are
// (behind a public link the catalogue is not there: models show without their provider)
const { data: models } = await useMyLazyFetch<Model[]>('/models', { immediate: !isShared.value })
const modelsById = computed(() => new Map((models.value ?? []).map(m => [m.id, m])))

useBreadcrumbLabel(() => batch.value?.name)
useSeoMeta({
  title: () => batch.value?.name ?? 'Batch',
})

const isActive = computed(() => batch.value?.status === 'running' || batch.value?.status === 'pending')

// The experiments run in the background: follow them until they are all done
useRefreshOnRunStatus(refresh)

// One column per varied field, named after the step too when several steps are involved
// (an agent that runs twice is two steps: "Grader" and "Grader #2"). The dataset is no step's.
const multipleAgents = computed(() => new Set(batch.value?.variations.filter(v => v.field !== 'dataset_id').map(v => v.step_key)).size > 1)
const fieldNames: Record<string, string> = {
  model_id: 'Model',
  prompt_version_id: 'Prompt version',
  temperature: 'Temperature',
  param: 'Parameter',
  dataset_id: 'Dataset',
}
// A parameter's axis is named after the parameter it varies
const axes = computed(() => (batch.value?.variations ?? []).map((v) => {
  const name = v.field === 'param' && v.param
    ? v.param
    : fieldNames[v.field]
  return {
    key: `${v.step_key}:${v.field}:${v.param ?? ''}`,
    step_key: v.step_key,
    agent_name: v.agent_name,
    field: v.field,
    param: v.param ?? null,
    title: multipleAgents.value && v.field !== 'dataset_id'
      ? `${v.agent_name} · ${name}`
      : name,
    values: v.values.map(value => value.label),
    // Models read better under their provider: a comparison across providers is the point of most batches
    providerGroups: v.field === 'model_id'
      ? groupByProvider(v.values)
      : [],
  }
}))

function groupByProvider(values: Batch['variations'][number]['values']) {
  const groups = new Map<string, string[]>()
  for (const { value, label } of values) {
    const provider = (typeof value === 'number'
      ? modelsById.value.get(value)?.provider
      : undefined) ?? ''
    const key = provider
      ? providerMeta(provider).key
      : ''
    groups.set(key, [
      ...(groups.get(key) ?? []),
      label,
    ])
  }
  return [
    ...groups.keys(),
  ]
    .sort((a, b) => (a && b)
      ? compareProviders(a, b)
      : Number(!a) - Number(!b))
    .map(key => ({
      key,
      label: key
        ? providerLabel(key)
        : '',
      names: groups.get(key)!,
    }))
}

// With several steps, one column per axis would make the table unreadable: the table gets a single
// configuration column instead, with one line per step listing what varies on it
const agentGroups = computed(() => {
  const groups = new Map<string, { step_key: string, name: string, axes: typeof axes.value }>()
  for (const axis of axes.value) {
    const group = groups.get(axis.step_key) ?? { step_key: axis.step_key, name: axis.agent_name, axes: [] }
    group.axes.push(axis)
    groups.set(axis.step_key, group)
  }
  return [
    ...groups.values(),
  ]
})

interface AxisRef { step_key: string, field: string, param: string | null }

function coordinateOf(experiment: Batch['experiments'][number], axis: AxisRef) {
  return experiment.coordinates.find(c => c.step_key === axis.step_key && c.field === axis.field && (c.param ?? null) === axis.param)
}

function labelOf(experiment: Batch['experiments'][number], axis: AxisRef) {
  return coordinateOf(experiment, axis)?.label ?? '—'
}

// The provider of the model an experiment ran on this axis, once the catalogue has loaded
function providerOf(experiment: Batch['experiments'][number], axis: AxisRef) {
  if (axis.field !== 'model_id')
    return undefined
  const value = coordinateOf(experiment, axis)?.value
  return typeof value === 'number'
    ? modelsById.value.get(value)?.provider
    : undefined
}

const finished = computed(() => (batch.value?.experiments ?? []).filter(e => e.status === 'completed').length)

// The analysis takes the latest completed execution of each experiment, even when a later one failed or is running
const completedExecutionIds = computed(() => (batch.value?.experiments ?? [])
  .map(e => e.last_completed_execution_id)
  .filter((id): id is number => id !== null))
const analyzeLink = computed(() => completedExecutionIds.value.length > 0
  ? {
      path: '/analyses/new',
      query: {
        executions: completedExecutionIds.value.join(','),
        name: batch.value?.name,
      },
    }
  : undefined)

// --- Actions ---

const showCancelDialog = ref(false)
const isCancelling = ref(false)
async function handleCancel() {
  showCancelDialog.value = false
  isCancelling.value = true
  const result = await cancelBatch(batchId.value)
  isCancelling.value = false
  if (result.success) {
    ok('Batch cancelled', { description: `${result.data.cancelled} running experiments stopped.` })
    await refresh()
  }
  else {
    fail('Couldn’t cancel the batch')
  }
}

const isRerunning = ref(false)
async function handleRerun() {
  isRerunning.value = true
  const result = await rerunBatch(batchId.value)
  isRerunning.value = false
  if (result.success) {
    const { started, skipped } = result.data
    const description = skipped
      ? `${started} experiments started, ${skipped} already running.`
      : `${started} experiments started. A new execution was created for each.`
    ok('Batch re-run started', { description })
    await refresh()
  }
  else {
    fail('Couldn’t re-run the batch')
  }
}

const showDeleteDialog = ref(false)
const isDeleting = ref(false)
async function handleDelete() {
  isDeleting.value = true
  const result = await deleteBatch(batchId.value)
  isDeleting.value = false
  showDeleteDialog.value = false
  if (result.success) {
    ok('Batch deleted', { description: 'Its experiments were kept.' })
    await navigateTo('/batches')
  }
  else {
    fail('Couldn’t delete the batch')
  }
}
</script>

<template>
  <div class="pb-6">
    <BaseLoadingState v-if="pending && !batch" />
    <BaseErrorState
      v-else-if="error && !batch"
      :kind="fetchErrorKind(error)"
      action-to="/batches"
      action-label="Back to batches"
      @retry="refresh()"
    />

    <div v-else-if="batch" class="mx-auto flex max-w-6xl flex-col gap-8">
      <AppPageActions>
        <UIGuardedButton
          v-if="isActive"
          variant="soft"
          color="neutral"
          icon="i-ph-stop-circle-bold"
          size="sm"
          :loading="isCancelling"
          @click="() => { showCancelDialog = true }"
        >
          Cancel all
        </UIGuardedButton>
        <UIGuardedButton
          :data-tooltip="canEdit ? 'Create a new execution of every experiment that is not running' : undefined"
          variant="soft"
          color="neutral"
          icon="i-ph-play-bold"
          size="sm"
          :loading="isRerunning"
          :disabled="isActive"
          @click="handleRerun"
        >
          Re-run
        </UIGuardedButton>
        <UIGuardedButton
          :data-tooltip="!canEdit ? undefined : analyzeLink ? 'Compare the completed experiments to a ground-truth column' : 'Available once an experiment has completed'"
          color="neutral"
          variant="soft"
          icon="i-ph-chart-bar-bold"
          size="sm"
          :disabled="!analyzeLink"
          :to="analyzeLink"
        >
          Analyze
        </UIGuardedButton>
        <UButton
          color="neutral"
          variant="soft"
          icon="i-ph-download-simple-bold"
          size="sm"
          :loading="downloadingZip"
          @click="downloadBatch(batch.id)"
        >
          Download
        </UButton>
        <SharesButton v-if="batch" kind="batch" :item-id="batch.id" />
        <UDropdownMenu
          v-if="canEdit"
          :items="[{ label: 'Delete batch', icon: 'i-ph-trash-bold', color: 'error', onSelect: () => { showDeleteDialog = true } }]"
          :content="{ align: 'end' }"
        >
          <UButton icon="i-ph-dots-three-bold" color="neutral" variant="ghost" size="sm" aria-label="More actions" />
        </UDropdownMenu>
      </AppPageActions>

      <div>
        <h1 class="flex items-center gap-2.5 text-xl font-semibold text-highlighted">
          <UIStatusIcon :status="batch.status" size="size-5" tooltip />
          <span class="min-w-0 text-balance">{{ batch.name }}</span>
          <UIStatusHistory :earlier="batch.earlier_execution_statuses" />
        </h1>
        <div class="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
          <UIMetaItem icon="i-ph-hash-bold" label="Batch">
            {{ batch.id }}
          </UIMetaItem>
          <UIMetaItem icon="i-ph-calendar-blank-bold" label="Created">
            {{ formatDate(batch.created_at) }}
          </UIMetaItem>
          <UIPerson v-if="batch.author" :person="batch.author" label="Created by" />
          <UIMetaItem v-if="batch.dataset_name" icon="i-ph-database-bold" label="Dataset">
            <UIMetaLink v-if="batch.dataset_id" :to="`/datasets/${batch.dataset_id}`">
              {{ batch.dataset_name }}
            </UIMetaLink>
            <span v-else class="truncate text-toned">{{ batch.dataset_name }}</span>
          </UIMetaItem>
          <UIMetaItem v-if="batch.base_experiment_id" icon="i-ph-git-fork-bold" label="Derived from">
            <UIMetaLink :to="`/experiments/${batch.base_experiment_id}`">
              {{ batch.base_experiment_name }}
            </UIMetaLink>
          </UIMetaItem>
        </div>
        <p v-if="batch.description" class="mt-2 max-w-prose whitespace-pre-wrap text-sm text-toned text-pretty">
          {{ batch.description }}
        </p>
        <StudiesItemStudies v-if="!isShared" :id="batch.id" kind="batch" class="mt-2.5" />
      </div>

      <dl class="flex flex-wrap gap-x-10 gap-y-4">
        <div>
          <dt class="text-xs text-muted">
            Completed
          </dt>
          <dd class="mt-0.5 text-lg font-semibold text-highlighted tabular-nums">
            {{ finished }} / {{ batch.experiments.length }}
          </dd>
        </div>
        <div v-if="batch.counts.failed">
          <dt class="text-xs text-muted">
            Failed
          </dt>
          <dd class="mt-0.5 text-lg font-semibold text-error tabular-nums">
            {{ batch.counts.failed }}
          </dd>
        </div>
        <div v-if="batch.counts.cancelled">
          <dt class="text-xs text-muted">
            Cancelled
          </dt>
          <dd class="mt-0.5 text-lg font-semibold text-warning tabular-nums">
            {{ batch.counts.cancelled }}
          </dd>
        </div>
        <div v-for="axis in axes" :key="axis.key">
          <dt class="text-xs text-muted">
            {{ axis.title }}
          </dt>
          <dd v-if="axis.providerGroups.length" class="mt-1.5 flex flex-col gap-0.5 text-sm text-highlighted">
            <span v-for="group in axis.providerGroups" :key="group.key" class="inline-flex items-center gap-1.5">
              <UIProviderIcon v-if="group.key" :provider="group.key" />
              <span v-if="group.label" class="text-muted">{{ group.label }}</span>
              {{ group.names.join(', ') }}
            </span>
          </dd>
          <dd v-else class="mt-1.5 text-sm text-highlighted">
            {{ axis.values.join(', ') }}
          </dd>
        </div>
      </dl>

      <ExperimentsSection id="experiments" title="Experiments" icon="i-ph-flask-bold" description="One experiment per combination. Open one to see its configuration and executions.">
        <div class="overflow-x-auto rounded-lg border border-default">
          <table class="w-full text-sm">
            <thead class="border-b border-default text-start text-xs text-muted">
              <tr>
                <th v-if="multipleAgents" scope="col" class="px-4 py-2 font-medium">
                  Configuration
                </th>
                <template v-else>
                  <th v-for="axis in axes" :key="axis.key" scope="col" class="px-4 py-2 font-medium">
                    {{ axis.title }}
                  </th>
                </template>
                <th scope="col" class="px-4 py-2 font-medium">
                  Status
                </th>
                <th scope="col" class="px-4 py-2 text-end font-medium">
                  Rows
                </th>
                <th scope="col" class="px-4 py-2 text-end font-medium">
                  Runs
                </th>
                <th scope="col" class="px-4 py-2 text-end font-medium">
                  Tokens
                </th>
                <th scope="col" class="px-4 py-2 text-end font-medium">
                  Cost
                </th>
                <th scope="col" class="px-4 py-2 text-end font-medium">
                  Duration
                </th>
              </tr>
            </thead>
            <tbody class="divide-y divide-default">
              <tr v-for="experiment in batch.experiments" :key="experiment.id" class="relative hover:bg-elevated/50">
                <!-- Stretched link on the first cell: the whole row opens the experiment -->
                <td v-if="multipleAgents" class="px-4 py-2.5">
                  <NuxtLink
                    :to="`/experiments/${experiment.id}`"
                    class="grid grid-cols-[minmax(0,10rem)_minmax(0,1fr)] items-center gap-x-3 gap-y-1.5 outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-inverted"
                  >
                    <span v-for="group in agentGroups" :key="group.step_key" class="contents">
                      <span class="truncate text-xs text-muted" :title="group.name">{{ group.name }}</span>
                      <span class="flex flex-wrap items-center gap-x-2 gap-y-0.5 font-medium text-highlighted">
                        <template v-for="(axis, index) in group.axes" :key="axis.key">
                          <span v-if="index > 0" class="font-normal text-muted" aria-hidden="true">·</span>
                          <ModelsLabel v-if="axis.field === 'model_id'" :name="labelOf(experiment, axis)" :provider="providerOf(experiment, axis)" />
                          <span v-else :class="index > 0 && 'font-normal text-toned'">{{ labelOf(experiment, axis) }}</span>
                        </template>
                      </span>
                    </span>
                  </NuxtLink>
                </td>
                <template v-else>
                  <td v-for="(axis, index) in axes" :key="axis.key" class="px-4 py-2.5">
                    <NuxtLink
                      v-if="index === 0"
                      :to="`/experiments/${experiment.id}`"
                      class="font-medium text-highlighted outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-inverted"
                    >
                      <ModelsLabel v-if="axis.field === 'model_id'" :name="labelOf(experiment, axis)" :provider="providerOf(experiment, axis)" />
                      <template v-else>
                        {{ labelOf(experiment, axis) }}
                      </template>
                    </NuxtLink>
                    <ModelsLabel v-else-if="axis.field === 'model_id'" class="text-toned" :name="labelOf(experiment, axis)" :provider="providerOf(experiment, axis)" />
                    <span v-else class="text-toned">{{ labelOf(experiment, axis) }}</span>
                  </td>
                </template>
                <td class="px-4 py-2.5">
                  <div class="flex items-center gap-3">
                    <UIStatusBadge :status="experiment.status" />
                    <UIStatusHistory :earlier="experiment.execution_statuses?.slice(1)" />
                    <UIRunProgress :experiment-id="experiment.id" />
                  </div>
                </td>
                <td class="px-4 py-2.5 text-end">
                  <UIRowCount :rows="experiment.row_count" tone="quiet" />
                  <span v-if="experiment.rows_failed" class="ms-2 text-xs text-error">{{ experiment.rows_failed }} failed</span>
                </td>
                <td class="px-4 py-2.5 text-end tabular-nums text-toned">
                  {{ experiment.execution_count || '—' }}
                </td>
                <td class="px-4 py-2.5 text-end tabular-nums text-toned">
                  <span :title="formatCount(experiment.total_tokens)">{{ formatTokens(experiment.total_tokens) }}</span>
                </td>
                <td class="px-4 py-2.5 text-end tabular-nums text-toned">
                  <span :title="formatCostPrecise(experiment.total_cost_usd)">{{ formatCost(experiment.total_cost_usd) }}</span>
                </td>
                <td class="px-4 py-2.5 text-end tabular-nums text-toned">
                  {{ formatElapsed(experiment.duration_seconds) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </ExperimentsSection>

      <ExperimentsSection v-if="!isShared" id="notes" title="Notes" icon="i-ph-notepad-bold" description="What you notice and decide about this batch. Notes show up in the activity of every study that holds it.">
        <LazyNotesJournal kind="batch" :item-id="batch.id" />
      </ExperimentsSection>
    </div>

    <BaseConfirmDialog
      v-model:open="showCancelDialog"
      title="Stop the whole batch?"
      message="Every experiment still running or waiting stops now. You can re-run the batch later."
      confirm-label="Stop all"
      variant="warning"
      :loading="isCancelling"
      @confirm="handleCancel"
    />

    <BaseConfirmDialog
      v-model:open="showDeleteDialog"
      title="Delete batch?"
      :message="`Only the grouping is removed. Its ${batch?.experiments.length} experiments, executions and results are kept as ordinary experiments.`"
      confirm-label="Delete"
      variant="error"
      :loading="isDeleting"
      @confirm="handleDelete"
    />
  </div>
</template>
