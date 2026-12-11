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
import type { ModelFormValues } from '~/components/Models/Form.vue'
import type { Model, ProviderStatus } from '~/types'

// Page meta
definePageMeta({
  title: 'Models',
})

// Fetch data directly in the page. Deep, because the status switch flips `is_active` in place
const { data: models, pending, error, refresh } = await useMyLazyFetch<Model[]>('/models', { deep: true })
const { data: providerStatuses } = await useMyLazyFetch<ProviderStatus[]>('/providers')

// Composables
const { createModel, updateModel, deleteModel: deleteModelApi, toggleModelStatus: toggleStatus } = useModels()
const { search, filters, definitions: filterDefinitions, groupBy, sortBy, filtered, groups, isCollapsed, toggleCollapsed, clear: clearFilters } = useModelFilters(models)
const { showCreateSuccess, showUpdateSuccess, showDeleteSuccess, showCreateError, showUpdateError, showDeleteError } = useStandardToast()

// Whether the backend holds an API key for a provider, by canonical key
const providerStatus = computed(() => Object.fromEntries(
  (providerStatuses.value ?? []).map(item => [providerMeta(item.provider).key, item]),
))

// Page meta
useSeoMeta({
  title: 'Models',
  description: 'Manage available AI models for your experiments.',
})

// State
const showCreateModal = ref(false)
const showEditModal = ref(false)
const showDeleteModal = ref(false)
const editingModel = ref<Model | null>(null)
const modelToDelete = ref<Model | null>(null)
const isCreating = ref(false)
const isUpdating = ref(false)
const isDeleting = ref(false)

function emptyForm(): ModelFormValues {
  return {
    name: '',
    provider: '',
    description: '',
    supports_temperature: true,
    default_temperature: null,
    params: [],
    is_active: true,
  }
}

// An emptied number field may hold '' rather than null
function temperatureOrNull(value: number | string | null): number | null {
  return value === null || value === ''
    ? null
    : Number(value)
}

const createForm = ref<ModelFormValues>(emptyForm())
const editForm = ref<ModelFormValues>(emptyForm())

// Computed: a parameter row still wrong says why under itself
function formValid(form: ModelFormValues) {
  return !!form.name.trim() && !!form.provider.trim() && draftParams(form.params) !== null
}

const createFormValid = computed(() => formValid(createForm.value))
const editFormValid = computed(() => formValid(editForm.value))

// What the API takes from the form
function formBody(form: ModelFormValues) {
  return {
    ...form,
    // null, not undefined: an emptied field clears the temperature
    default_temperature: temperatureOrNull(form.default_temperature),
    params: draftParams(form.params) ?? [],
  }
}

// Methods
function resetCreateForm() {
  createForm.value = emptyForm()
}

function resetEditForm() {
  editForm.value = emptyForm()
}

async function handleCreateModel() {
  if (!createFormValid.value)
    return

  isCreating.value = true
  try {
    const result = await createModel(formBody(createForm.value))
    if (result.success) {
      showCreateSuccess('Model')
      showCreateModal.value = false
      // Refresh the models list
      await refresh()
    }
    else {
      showCreateError('Model', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
  }
  catch (error) {
    showCreateError('Model', error instanceof Error
      ? error.message
      : undefined)
  }
  finally {
    isCreating.value = false
  }
}

function editModel(model: Model) {
  editingModel.value = model
  editForm.value = {
    name: model.name,
    provider: model.provider,
    description: model.description || '',
    supports_temperature: model.supports_temperature,
    default_temperature: model.default_temperature ?? null,
    params: paramDrafts(model.params),
    is_active: model.is_active,
  }
  showEditModal.value = true
}

async function handleUpdateModel() {
  if (!editingModel.value || !editFormValid.value)
    return

  isUpdating.value = true
  try {
    const result = await updateModel(editingModel.value.id, formBody(editForm.value))
    if (result.success) {
      showUpdateSuccess('Model')
      showEditModal.value = false
      // Refresh the models list
      await refresh()
    }
    else {
      showUpdateError('Model', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
  }
  catch (error) {
    showUpdateError('Model', error instanceof Error
      ? error.message
      : undefined)
  }
  finally {
    isUpdating.value = false
  }
}

async function handleToggleStatus(model: Model) {
  // Flip it right away: the switch is used in bursts and shouldn't wait on the network
  model.is_active = !model.is_active
  try {
    const result = await toggleStatus(model.id)
    if (!result.success) {
      model.is_active = !model.is_active
      showUpdateError('Model status', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
  }
  catch (error) {
    model.is_active = !model.is_active
    showUpdateError('Model status', error instanceof Error
      ? error.message
      : undefined)
  }
}

function confirmDelete(model: Model) {
  modelToDelete.value = model
  showDeleteModal.value = true
}

async function handleDeleteModel() {
  if (!modelToDelete.value)
    return

  isDeleting.value = true
  try {
    const result = await deleteModelApi(modelToDelete.value.id)
    if (result.success) {
      showDeleteSuccess('Model')
      showDeleteModal.value = false
      // Refresh the models list
      await refresh()
    }
    else {
      showDeleteError('Model', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
  }
  catch (error) {
    showDeleteError('Model', error instanceof Error
      ? error.message
      : undefined)
  }
  finally {
    isDeleting.value = false
  }
}

useCreateFromQuery(() => handleCreateClick())

function handleCreateClick() {
  resetCreateForm()
  showCreateModal.value = true
}

// Reset only once the leave transition is done, otherwise the modal empties while it fades out
function handleEditLeave() {
  resetEditForm()
  editingModel.value = null
}

function handleDeleteLeave() {
  modelToDelete.value = null
}
</script>

<template>
  <BasePageContent
    :loading="pending && !models"
    :error="!models && !!error"
    :error-kind="fetchErrorKind(error)"
    @retry="refresh()"
  >
    <template #before-content>
      <UIGuardedButton
        color="neutral"
        variant="soft"
        icon="i-ph-plus-bold"
        size="sm"
        @click="handleCreateClick"
      >
        New model
      </UIGuardedButton>
    </template>

    <!-- Models -->
    <div v-if="models && models.length > 0" class="overflow-hidden rounded-lg border border-default">
      <ModelsFilters
        v-model:search="search"
        v-model:filters="filters"
        v-model:group-by="groupBy"
        v-model:sort-by="sortBy"
        :definitions="filterDefinitions"
        :total="models.length"
        :shown="filtered.length"
        :loading="pending"
        @refresh="refresh"
      />

      <ModelsList
        v-if="filtered.length > 0"
        :groups="groups"
        :grouped="groupBy !== null"
        :show-provider="groupBy !== 'provider'"
        :is-collapsed="isCollapsed"
        :provider-status="providerStatus"
        @toggle-group="toggleCollapsed"
        @edit="editModel"
        @toggle-status="handleToggleStatus"
        @delete="confirmDelete"
      />

      <!-- No Results State -->
      <div v-else class="p-6">
        <BaseEmptyState
          title="No models match your filters"
          message="Try another search, or clear the filters."
          icon="i-ph-magnifying-glass-bold"
          action-label="Clear filters"
          action-icon="i-ph-x-bold"
          @action="clearFilters"
        />
      </div>
    </div>

    <!-- Empty State -->
    <BaseEmptyState
      v-else-if="!pending"
      title="No models yet"
      message="Start by adding your first AI model"
      icon="i-ph-cpu-bold"
      action-label="New model"
      action-requires="editor"
      @action="handleCreateClick"
    />

    <!-- Create Model Modal -->
    <BaseCrudModal
      v-model:open="showCreateModal"
      title="Model"
      size="lg"
      mode="create"
      :loading="isCreating"
      :disabled="!createFormValid"
      @submit="handleCreateModel"
      @after-leave="resetCreateForm"
    >
      <ModelsForm v-model="createForm" name-placeholder="e.g. gpt-4-turbo" />
      <template #footerStart>
        <USwitch v-model="createForm.is_active" label="Active" size="sm" />
      </template>
    </BaseCrudModal>

    <!-- Edit Model Modal -->
    <BaseCrudModal
      v-model:open="showEditModal"
      title="Model"
      size="lg"
      mode="edit"
      :loading="isUpdating"
      :disabled="!editFormValid"
      @submit="handleUpdateModel"
      @after-leave="handleEditLeave"
    >
      <ModelsForm v-model="editForm" />
      <template #footerStart>
        <USwitch v-model="editForm.is_active" label="Active" size="sm" />
      </template>
    </BaseCrudModal>

    <!-- Delete Confirmation Modal -->
    <BaseConfirmDialog
      v-model:open="showDeleteModal"
      title="Delete model?"
      :message="`“${modelToDelete?.name}” is cleared from the agents and experiments that use it. This can’t be undone.`"
      confirm-label="Delete"
      variant="error"
      :loading="isDeleting"
      @confirm="handleDeleteModel"
      @after-leave="handleDeleteLeave"
    />
  </BasePageContent>
</template>
