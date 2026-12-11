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
import type { PromptVersionFormValues } from '~/components/Prompt/PromptVersionForm.vue'
import type { JsonObject, Prompt, PromptVersion } from '~/types'

// Route params
const route = useRoute()
const router = useRouter()
const promptId = Number.parseInt(route.params.id as string)

// Composables
const { canEdit } = useCurrentWorkspace()
const { updatePrompt, getPromptVersions, createPromptVersion, updatePromptVersion, deletePromptVersion } = usePrompts()
const { showUpdateSuccess, showCreateSuccess, showDeleteSuccess, showUpdateError, showCreateError, showDeleteError } = useStandardToast()

// Fetch prompt details
const { data: prompt, refresh, pending, error } = await useMyLazyFetch<Prompt>(`/prompts/${promptId}`)

useBreadcrumbLabel(() => prompt.value?.name)

// Page meta
useSeoMeta({
  title: computed(() => prompt.value
    ? `${prompt.value.name} - Prompts`
    : 'Prompt Details'),
  description: computed(() => prompt.value?.description || 'View and manage prompt versions'),
})

// Versions: newest first. Which one is the default is shown on its row, not by its position.
const versions = ref<PromptVersion[]>([])
const versionsLoading = ref(true)
// A failed load must not read as "no versions yet"
const versionsError = ref(false)

const sortedVersions = computed(() =>
  [...versions.value].sort((a, b) => parseApiDate(b.created_at).getTime() - parseApiDate(a.created_at).getTime()),
)

async function loadVersions() {
  versionsLoading.value = true
  versionsError.value = false
  try {
    const result = await getPromptVersions(promptId)
    if (result.success)
      versions.value = (result.data as PromptVersion[]) || []
    else
      versionsError.value = true
  }
  catch {
    console.error('Error loading versions')
    versionsError.value = true
  }
  finally {
    versionsLoading.value = false
  }
}

// The selected version lives in the URL (?v=), so a refresh or a shared link lands on the same one
const selectedId = computed<number | null>({
  get() {
    const fromQuery = Number.parseInt(String(route.query.v))
    if (versions.value.some(version => version.id === fromQuery))
      return fromQuery
    return (versions.value.find(version => version.is_default) ?? sortedVersions.value[0])?.id ?? null
  },
  set(id) {
    // Another version means another "version before": a base picked by hand does not follow
    router.replace({
      query: { ...route.query, v: id ?? undefined, base: undefined },
    })
  },
})

const selected = computed(() => versions.value.find(version => version.id === selectedId.value) ?? null)

// Changes view: also in the URL (?diff=1&base=), so a link opens on the same comparison
const canCompare = computed(() => versions.value.length >= 2)
const changesOn = computed(() => route.query.diff === '1' && canCompare.value)
const pickedBaseId = computed(() => {
  const id = Number.parseInt(String(route.query.base))
  return Number.isNaN(id)
    ? null
    : id
})

const { base, diff, stats, load: loadDiff } = usePromptDiff(sortedVersions, selected, pickedBaseId)
const baseCandidates = computed(() => sortedVersions.value.filter(version => version.id !== selectedId.value))

function setChanges(on: boolean) {
  if (on)
    loadDiff()
  router.replace({
    query: {
      ...route.query,
      diff: on ? '1' : undefined,
      base: on ? route.query.base : undefined,
    },
  })
}

function setBase(id: number) {
  router.replace({
    query: {
      ...route.query,
      base: String(id),
    },
  })
}

// On desktop the block fills the page (top bar and body padding taken off), so only the panes inside scroll
const frame = 'min-h-[26rem] overflow-hidden rounded-lg border border-default lg:h-[calc(100dvh-var(--ui-header-height)-3rem-1px)]'

// What the right-hand pane is doing
const mode = ref<'view' | 'edit' | 'create'>('view')
const saving = ref(false)

function emptyForm(): PromptVersionFormValues {
  return {
    version: '',
    system_prompt: '',
    user_prompt: '',
    variables: [],
    notes: '',
    is_active: true,
    is_default: false,
    output_format: 'text',
    output_schema: '',
  }
}

function formFrom(version: PromptVersion): PromptVersionFormValues {
  return {
    version: version.version,
    system_prompt: version.system_prompt || '',
    user_prompt: version.user_prompt || '',
    variables: parseVariables(version.variables || ''),
    notes: version.notes || '',
    is_active: version.is_active,
    is_default: version.is_default,
    output_format: version.output_format,
    output_schema: version.output_schema
      ? formatSchema(version.output_schema)
      : '',
  }
}

const form = ref<PromptVersionFormValues>(emptyForm())
// Compared against to know whether leaving would lose work
const initialForm = ref(JSON.stringify(form.value))
const dirty = computed(() => mode.value !== 'view' && JSON.stringify(form.value) !== initialForm.value)

function openForm(next: 'edit' | 'create', values: PromptVersionFormValues) {
  form.value = values
  initialForm.value = JSON.stringify(values)
  mode.value = next
}

function startEdit() {
  if (canEdit.value && selected.value)
    openForm('edit', formFrom(selected.value))
}

// A new version starts as a copy of the one on screen: prompts are iterated, not rewritten
function startCreate() {
  if (!canEdit.value)
    return
  const base = selected.value
    ? formFrom(selected.value)
    : emptyForm()
  // The first version needs no thinking about numbering
  openForm('create', {
    ...base,
    version: selected.value ? '' : '1',
    notes: '',
    is_default: false,
  })
}

// Leaving the form with unsaved changes asks first; everything else goes straight through
const showDiscardDialog = ref(false)
let afterDiscard: (() => void) | null = null

function guard(action: () => void) {
  if (!dirty.value) {
    action()
    return
  }
  afterDiscard = action
  showDiscardDialog.value = true
}

function confirmDiscard() {
  showDiscardDialog.value = false
  mode.value = 'view'
  afterDiscard?.()
  afterDiscard = null
}

function cancelForm() {
  guard(() => {
    mode.value = 'view'
  })
}

function select(id: number) {
  if (id === selectedId.value && mode.value !== 'create')
    return
  guard(() => {
    mode.value = 'view'
    selectedId.value = id
  })
}

function payloadFrom(values: PromptVersionFormValues) {
  return {
    version: values.version.trim(),
    system_prompt: values.system_prompt.trim() || null,
    user_prompt: values.user_prompt.trim() || null,
    variables: stringifyVariables(values.variables) || null,
    notes: values.notes.trim() || null,
    is_active: values.is_active,
    is_default: values.is_default,
    output_format: values.output_format,
    // Checked by the form before it saves
    output_schema: values.output_format === 'schema'
      ? JSON.parse(values.output_schema) as JsonObject
      : null,
  }
}

async function save() {
  saving.value = true
  try {
    if (mode.value === 'create') {
      const result = await createPromptVersion(promptId, payloadFrom(form.value))
      if (!result.success) {
        return showCreateError('Version', typeof result.error === 'string'
          ? result.error
          : undefined)
      }
      showCreateSuccess('Version')
      await loadVersions()
      mode.value = 'view'
      selectedId.value = (result.data as PromptVersion).id
    }
    else if (selected.value) {
      const result = await updatePromptVersion(selected.value.id, payloadFrom(form.value))
      if (!result.success) {
        return showUpdateError('Version', typeof result.error === 'string'
          ? result.error
          : undefined)
      }
      showUpdateSuccess('Version')
      await loadVersions()
      mode.value = 'view'
    }
  }
  catch (err) {
    const message = err instanceof Error
      ? err.message
      : undefined
    if (mode.value === 'create')
      showCreateError('Version', message)
    else
      showUpdateError('Version', message)
  }
  finally {
    saving.value = false
  }
}

// One-click changes from the actions menu
async function patchSelected(patch: { is_default?: boolean, is_active?: boolean }) {
  if (!selected.value)
    return
  const result = await updatePromptVersion(selected.value.id, patch)
  if (result.success) {
    await loadVersions()
  }
  else {
    showUpdateError('Version', typeof result.error === 'string'
      ? result.error
      : undefined)
  }
}

// Delete
const showDeleteDialog = ref(false)
const deleting = ref(false)
// Snapshot for the dialog text: the selection changes as soon as the delete succeeds, mid fade-out
const deleteLabel = ref('')

function requestDelete() {
  deleteLabel.value = selected.value?.version ?? ''
  showDeleteDialog.value = true
}

async function confirmDelete() {
  if (!selected.value)
    return
  deleting.value = true
  try {
    const result = await deletePromptVersion(selected.value.id)
    if (!result.success) {
      return showDeleteError('Version', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
    showDeleteSuccess('Version')
    showDeleteDialog.value = false
    selectedId.value = null
    await loadVersions()
  }
  catch (err) {
    showDeleteError('Version', err instanceof Error
      ? err.message
      : undefined)
  }
  finally {
    deleting.value = false
  }
}

// Prompt details (name, description, tags): rare, so a small modal is enough
const showEditPromptModal = ref(false)
const updatingPrompt = ref(false)
const editPromptData = ref({ name: '', description: '', tag_ids: [] as number[] })

watch(prompt, (value) => {
  if (value) {
    editPromptData.value = {
      name: value.name,
      description: value.description || '',
      tag_ids: value.tags.map(tag => tag.id),
    }
  }
}, { immediate: true })

onMounted(async () => {
  await loadVersions()
  // Arriving from "New prompt": the first version is the next thing to write
  if (route.query.new) {
    await router.replace({ query: {} })
    startCreate()
  }
})

async function handleEditPrompt() {
  if (!editPromptData.value.name.trim())
    return
  updatingPrompt.value = true
  try {
    const result = await updatePrompt(promptId, editPromptData.value)
    if (!result.success) {
      return showUpdateError('Prompt', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
    showUpdateSuccess('Prompt')
    showEditPromptModal.value = false
    await refresh()
  }
  catch (err) {
    showUpdateError('Prompt', err instanceof Error
      ? err.message
      : undefined)
  }
  finally {
    updatingPrompt.value = false
  }
}

// Keyboard: arrows or j/k to move through versions, d for changes, e to edit, n for a new one.
// Typing in a field never triggers them, and the form has its own ⌘↵ / Esc.
// Esc is also caught here, for when focus is nowhere in the form (right after clicking Edit).
const anyDialogOpen = computed(() => showEditPromptModal.value || showDeleteDialog.value || showDiscardDialog.value)

function step(direction: 1 | -1) {
  if (mode.value !== 'view' || anyDialogOpen.value)
    return
  const list = sortedVersions.value
  const index = list.findIndex(version => version.id === selectedId.value)
  const next = list[Math.min(list.length - 1, Math.max(0, index + direction))]
  if (next)
    selectedId.value = next.id
}

defineShortcuts({
  arrowdown: () => step(1),
  j: () => step(1),
  arrowup: () => step(-1),
  k: () => step(-1),
  d: () => {
    if (mode.value === 'view' && !anyDialogOpen.value && canCompare.value)
      setChanges(!changesOn.value)
  },
  e: () => {
    if (mode.value === 'view' && !anyDialogOpen.value)
      startEdit()
  },
  n: () => {
    if (mode.value === 'view' && !anyDialogOpen.value)
      startCreate()
  },
  escape: () => {
    if (mode.value !== 'view' && !anyDialogOpen.value)
      cancelForm()
  },
})

// Leaving the page with unsaved edits
onBeforeRouteLeave((to) => {
  if (!dirty.value)
    return
  guard(() => router.push(to.fullPath))
  return false
})
</script>

<template>
  <BasePageContent
    :loading="pending && !prompt"
    :error="!prompt && !!error"
    :error-kind="fetchErrorKind(error)"
    back-to="/prompts"
    back-label="Back to prompts"
    @retry="refresh()"
  >
    <template #before-content>
      <UIGuardedButton
        variant="soft"
        color="neutral"
        icon="i-ph-pencil-simple-bold"
        size="sm"
        @click="() => { showEditPromptModal = true }"
      >
        Edit
      </UIGuardedButton>
      <UIGuardedButton
        color="neutral"
        variant="soft"
        icon="i-ph-plus-bold"
        size="sm"
        :disabled="mode === 'create'"
        @click="guard(startCreate)"
      >
        New version
      </UIGuardedButton>
    </template>

    <template v-if="prompt">
      <div v-if="versionsLoading && versions.length === 0" :class="frame" class="animate-pulse bg-muted/40" />

      <BaseErrorState
        v-else-if="versionsError && versions.length === 0 && mode !== 'create'"
        title="Couldn’t load the versions"
        @retry="loadVersions"
      />

      <BaseEmptyState
        v-else-if="versions.length === 0 && mode !== 'create'"
        title="No versions yet"
        message="Create the first version of this prompt to get started."
        icon="i-ph-file-text-bold"
        action-label="New version"
        action-requires="editor"
        @action="startCreate"
      />

      <div v-else :class="frame" class="grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)]">
        <PromptVersionList
          :versions="sortedVersions"
          :selected-id="selectedId"
          :drafting="mode === 'create'"
          :stats="stats"
          class="max-h-56 border-b border-default bg-muted/30 lg:max-h-none lg:border-e lg:border-b-0"
          @select="select"
          @create="guard(startCreate)"
        />

        <PromptVersionForm
          v-if="mode !== 'view'"
          v-model="form"
          :mode="mode"
          :saving="saving"
          @save="save"
          @cancel="cancelForm"
        />
        <PromptVersionView
          v-else-if="selected"
          :key="selected.id"
          :version="selected"
          :changes="changesOn"
          :can-compare="canCompare"
          :base="base"
          :bases="baseCandidates"
          :diff="diff"
          @update:changes="setChanges"
          @select-base="setBase"
          @edit="startEdit"
          @set-default="patchSelected({ is_default: true })"
          @toggle-active="patchSelected({ is_active: !selected.is_active })"
          @delete="requestDelete"
        />
      </div>
    </template>

    <!-- Prompt details -->
    <BaseCrudModal
      v-model:open="showEditPromptModal"
      title="Prompt"
      mode="edit"
      :loading="updatingPrompt"
      :disabled="!editPromptData.name.trim()"
      @submit="handleEditPrompt"
    >
      <UFormField label="Name" required>
        <UInput v-model="editPromptData.name" placeholder="e.g. Grader" autocomplete="off" class="w-full" />
      </UFormField>
      <UFormField label="Description">
        <UTextarea v-model="editPromptData.description" placeholder="What this prompt is for" :rows="3" class="w-full" />
      </UFormField>
      <UFormField label="Tags">
        <TagsInput v-model="editPromptData.tag_ids" />
      </UFormField>
    </BaseCrudModal>

    <BaseConfirmDialog
      v-model:open="showDeleteDialog"
      title="Delete version?"
      :message="`Version “${deleteLabel}” is cleared from the agents and experiments that use it. This can’t be undone.`"
      confirm-label="Delete"
      variant="error"
      :loading="deleting"
      @confirm="confirmDelete"
    />

    <BaseConfirmDialog
      v-model:open="showDiscardDialog"
      title="Discard changes?"
      message="This version has unsaved changes that will be lost."
      confirm-label="Discard"
      variant="warning"
      @confirm="confirmDiscard"
    />
  </BasePageContent>
</template>
