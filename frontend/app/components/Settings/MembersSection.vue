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
import type { CreatedInvitation, WorkspaceInvitation, WorkspaceMember, WorkspaceRole } from '~/types'
import { useClipboard } from '@vueuse/core'
import { apiErrorMessage } from '~/composables/useAnalyses'

const { members: api, invitations: invitationsApi } = useWorkspaceAdmin()
const { can } = useCurrentWorkspace()
const { user } = useAuth()
const { baseURL } = useRuntimeConfig().app
const { workspaces } = useWorkspaces()
const { ok, fail } = useStandardToast()
const { formatShortDate } = useUIHelpers()

const canManage = computed(() => can('owner'))

const ROLE_ITEMS: { label: string, value: WorkspaceRole }[] = [
  { label: 'Owner', value: 'owner' },
  { label: 'Editor', value: 'editor' },
  { label: 'Viewer', value: 'viewer' },
]
const INVITE_ROLE_ITEMS = ROLE_ITEMS.filter(item => item.value !== 'owner')
// A select item cannot hold null: 'never' stands for a link that works until it is revoked
type InviteLifetime = '1' | '7' | '30' | 'never'
const INVITE_LIFETIME_ITEMS: { label: string, value: InviteLifetime }[] = [
  { label: '1 day', value: '1' },
  { label: '7 days', value: '7' },
  { label: '30 days', value: '30' },
  { label: 'No expiry', value: 'never' },
]

const { data: members, refresh } = await useAsyncData('workspace-members', () => api.list(), { lazy: true })
const { data: invitations, refresh: refreshInvitations } = await useAsyncData(
  'workspace-invitations',
  async () => canManage.value
    ? await invitationsApi.list()
    : [] as WorkspaceInvitation[],
  { lazy: true },
)

function failed(error: unknown, title: string) {
  fail(title, apiErrorMessage(error))
}

// --- Members -----------------------------------------------------------------

async function changeRole(member: WorkspaceMember, role: WorkspaceRole) {
  if (role === member.role)
    return
  try {
    await api.setRole(member.user_id, role)
    ok('Role updated')
  }
  catch (error) {
    failed(error, 'Couldn’t change the role')
  }
  await refresh()
}

const memberToRemove = ref<WorkspaceMember | null>(null)
const removing = ref(false)
const isLeaving = computed(() => memberToRemove.value?.user_id === user.value?.id)

async function removeMember() {
  const member = memberToRemove.value
  if (!member)
    return
  removing.value = true
  try {
    await api.remove(member.user_id)
    memberToRemove.value = null
    if (isLeaving.value) {
      // The workspace is no longer yours: go to one that is, or to the list
      workspaces.value = null
      await navigateTo(withBase(baseURL, '/w'), { external: true })
      return
    }
    await refresh()
    ok('Member removed')
  }
  catch (error) {
    failed(error, 'Couldn’t remove the member')
  }
  finally {
    removing.value = false
  }
}

const email = ref('')
const newRole = ref<WorkspaceRole>('editor')
const adding = ref(false)
const addError = ref<string | null>(null)

async function addMember() {
  if (!email.value.trim() || adding.value)
    return
  adding.value = true
  addError.value = null
  try {
    await api.add(email.value.trim(), newRole.value)
    email.value = ''
    await refresh()
    ok('Member added')
  }
  catch (error) {
    addError.value = (apiErrorMessage(error) ?? 'The member could not be added. Check the email and try again.')
  }
  finally {
    adding.value = false
  }
}

// --- Invitations -------------------------------------------------------------

const inviteRole = ref<WorkspaceRole>('editor')
const inviteLifetime = ref<InviteLifetime>('7')
const creating = ref(false)
const created = ref<{ invitation: CreatedInvitation, link: string } | null>(null)
const { copy, copied } = useClipboard({ copiedDuring: 1500 })

async function createInvitation() {
  creating.value = true
  try {
    const days = inviteLifetime.value === 'never'
      ? null
      : Number(inviteLifetime.value)
    const invitation = await invitationsApi.create(inviteRole.value, days)
    created.value = {
      invitation,
      link: invitationsApi.link(invitation.token),
    }
    await refreshInvitations()
  }
  catch (error) {
    failed(error, 'Couldn’t create the invitation')
  }
  finally {
    creating.value = false
  }
}

const invitationToRevoke = ref<WorkspaceInvitation | null>(null)
const revoking = ref(false)

async function revoke() {
  const invitation = invitationToRevoke.value
  if (!invitation)
    return
  revoking.value = true
  try {
    await invitationsApi.revoke(invitation.id)
    // The link shown once is dead now: don't keep offering it.
    if (created.value?.invitation.id === invitation.id)
      created.value = null
    ok('Invitation revoked')
  }
  catch (error) {
    failed(error, 'Couldn’t revoke the invitation')
  }
  finally {
    revoking.value = false
    invitationToRevoke.value = null
  }
  await refreshInvitations()
}

function expiry(invitation: WorkspaceInvitation) {
  return invitation.expires_at
    ? `expires ${formatShortDate(invitation.expires_at)}`
    : 'no expiry'
}
</script>

<template>
  <!-- id: the target of "Invite and manage members" in the workspace menu -->
  <BaseSection id="members" title="Members" class="scroll-mt-6">
    <template #meta>
      <span v-if="members?.length" class="text-xs text-muted tabular-nums">{{ members.length }}</span>
    </template>

    <ul class="divide-y divide-default">
      <li v-for="member in members ?? []" :key="member.user_id" class="flex flex-wrap items-center gap-x-3 gap-y-2 min-h-12 px-4 py-2">
        <UAvatar :src="member.avatar_url ?? undefined" :alt="member.display_name" size="xs" />
        <div class="min-w-32 flex-1">
          <p class="truncate text-sm font-medium text-highlighted" :title="member.display_name">
            {{ member.display_name }}
            <span v-if="member.user_id === user?.id" class="ms-1 text-xs font-normal text-muted">you</span>
          </p>
          <p v-if="member.email" class="truncate text-xs text-muted" :title="member.email">
            {{ member.email }}
          </p>
        </div>
        <USelect
          v-if="canManage"
          :model-value="member.role"
          :items="ROLE_ITEMS"
          size="xs"
          class="w-28"
          :aria-label="`Role of ${member.display_name}`"
          @update:model-value="(role: WorkspaceRole) => changeRole(member, role)"
        />
        <span v-else class="w-28 text-end text-xs text-toned capitalize">{{ member.role }}</span>
        <UTooltip
          v-if="canManage || member.user_id === user?.id"
          :text="member.user_id === user?.id ? 'Leave the workspace' : 'Remove from the workspace'"
        >
          <UButton
            :icon="member.user_id === user?.id ? 'i-ph-sign-out-bold' : 'i-ph-user-minus-bold'"
            color="neutral"
            variant="ghost"
            size="xs"
            :aria-label="member.user_id === user?.id ? 'Leave the workspace' : `Remove ${member.display_name}`"
            @click="() => { memberToRemove = member }"
          />
        </UTooltip>
      </li>
    </ul>

    <template v-if="canManage">
      <form class="flex flex-wrap items-start gap-2 px-4 py-3 border-t border-default" @submit.prevent="addMember">
        <UFormField class="min-w-48 flex-1" :error="addError ?? undefined">
          <UInput
            v-model="email"
            type="email"
            size="sm"
            class="w-full"
            placeholder="Add someone by email"
            aria-label="Email of the person to add"
            @input="addError = null"
          />
        </UFormField>
        <USelect v-model="newRole" :items="ROLE_ITEMS" size="sm" class="w-28" aria-label="Role" />
        <UButton type="submit" size="sm" color="neutral" variant="soft" :disabled="!email.trim()" :loading="adding">
          Add
        </UButton>
        <p class="basis-full text-xs text-muted text-pretty">
          They must have signed in once. Otherwise, send an invitation link.
        </p>
      </form>

      <div class="flex flex-col gap-3 px-4 py-3 border-t border-default">
        <div class="flex flex-wrap items-center gap-2">
          <h3 class="me-auto text-sm font-medium text-highlighted">
            Invitation links
          </h3>
          <USelect v-model="inviteRole" :items="INVITE_ROLE_ITEMS" size="sm" class="w-28" aria-label="Role given by the link" />
          <USelect v-model="inviteLifetime" :items="INVITE_LIFETIME_ITEMS" size="sm" class="w-28" aria-label="How long the link works" />
          <UButton size="sm" color="neutral" variant="soft" icon="i-ph-link-bold" :loading="creating" @click="createInvitation">
            New link
          </UButton>
        </div>

        <div v-if="created" class="flex flex-col gap-1.5 rounded-md border border-default bg-elevated/50 p-3">
          <p class="text-xs text-toned">
            Anyone who opens this link joins as {{ created.invitation.role }}{{ created.invitation.expires_at ? ` until ${formatShortDate(created.invitation.expires_at)}` : ' until you revoke it' }}. Copy it now: it won’t be shown again.
          </p>
          <div class="flex items-center gap-2">
            <UInput :model-value="created.link" readonly size="sm" class="min-w-0 flex-1 font-mono" aria-label="Invitation link" @focus="($event.target as HTMLInputElement).select()" />
            <UButton size="sm" color="neutral" variant="outline" :icon="copied ? 'i-ph-check-bold' : 'i-ph-copy-bold'" @click="copy(created.link)">
              {{ copied ? 'Copied' : 'Copy' }}
            </UButton>
          </div>
        </div>

        <ul v-if="invitations?.length" class="divide-y divide-default rounded-md border border-default">
          <li v-for="invitation in invitations" :key="invitation.id" class="flex items-center gap-3 h-9 px-3 text-xs">
            <span class="capitalize text-toned">{{ invitation.role }}</span>
            <span class="text-muted">{{ expiry(invitation) }}</span>
            <span class="text-muted tabular-nums">{{ invitation.uses }} joined</span>
            <UButton
              class="ms-auto"
              size="xs"
              color="neutral"
              variant="ghost"
              :aria-label="`Revoke ${invitation.role} link`"
              @click="() => { invitationToRevoke = invitation }"
            >
              Revoke
            </UButton>
          </li>
        </ul>
        <p v-else-if="!created" class="text-xs text-muted">
          No pending link.
        </p>
      </div>
    </template>

    <BaseConfirmDialog
      :open="!!memberToRemove"
      :title="isLeaving ? 'Leave this workspace' : 'Remove member'"
      :message="isLeaving
        ? 'You will lose access to everything in this workspace until someone adds you back.'
        : `${memberToRemove?.display_name} will lose access to this workspace.`"
      :confirm-label="isLeaving ? 'Leave' : 'Remove'"
      variant="error"
      :loading="removing"
      @update:open="(value: boolean) => { if (!value) memberToRemove = null }"
      @confirm="removeMember"
    />

    <BaseConfirmDialog
      :open="!!invitationToRevoke"
      title="Revoke this link?"
      message="Anyone holding it can no longer join."
      confirm-label="Revoke link"
      variant="error"
      :loading="revoking"
      @update:open="(value: boolean) => { if (!value) invitationToRevoke = null }"
      @confirm="revoke"
    />
  </BaseSection>
</template>
