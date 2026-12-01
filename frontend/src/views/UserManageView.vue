<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import {
  ROLE_OPTIONS,
  createUserApi,
  listUsersApi,
  updateUserRolesApi,
  updateUserStatusApi,
  type UserCreatePayload,
  type UserItem,
} from '@/api/users'
import { useUserStore } from '@/stores/user'

const userStore = useUserStore()

const users = ref<UserItem[]>([])
const loading = ref(false)
const switchingUserId = ref<number | null>(null)

// 新建用户弹窗
const createDialogVisible = ref(false)
const creating = ref(false)
const createFormRef = ref<FormInstance>()
const createForm = reactive<UserCreatePayload>({
  username: '',
  password: '',
  role_codes: ['EMPLOYEE'],
})
const createRules: FormRules<UserCreatePayload> = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { max: 50, message: '用户名不能超过 50 个字符', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入初始密码', trigger: 'blur' },
    { min: 8, message: '密码长度至少 8 位', trigger: 'blur' },
  ],
  role_codes: [
    {
      type: 'array',
      required: true,
      min: 1,
      message: '请至少选择一个角色',
      trigger: 'change',
    },
  ],
}

// 分配角色弹窗
const roleDialogVisible = ref(false)
const savingRoles = ref(false)
const editingUser = ref<UserItem | null>(null)
const selectedRoles = ref<string[]>([])

function formatDateTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? ''
    : d.toLocaleString('zh-CN', { hour12: false })
}

async function fetchUsers(): Promise<void> {
  loading.value = true
  try {
    users.value = await listUsersApi()
  } finally {
    loading.value = false
  }
}

function openCreateDialog(): void {
  createForm.username = ''
  createForm.password = ''
  createForm.role_codes = ['EMPLOYEE']
  createDialogVisible.value = true
}

async function handleCreateUser(): Promise<void> {
  if (!createFormRef.value) return
  const valid = await createFormRef.value.validate().catch(() => false)
  if (!valid) return

  creating.value = true
  try {
    await createUserApi({
      username: createForm.username.trim(),
      password: createForm.password,
      role_codes: [...createForm.role_codes],
    })
    ElMessage.success('用户创建成功')
    createDialogVisible.value = false
    await fetchUsers()
  } finally {
    creating.value = false
  }
}

async function handleToggleStatus(
  user: UserItem,
  enabled: boolean,
): Promise<void> {
  const nextStatus = enabled ? 'active' : 'disabled'
  switchingUserId.value = user.id
  try {
    const updated = await updateUserStatusApi(user.id, nextStatus)
    user.status = updated.status
    ElMessage.success(
      `已${enabled ? '启用' : '禁用'}用户「${user.username}」`,
    )
  } catch {
    // 失败时重新拉取列表，恢复开关真实状态
    await fetchUsers()
  } finally {
    switchingUserId.value = null
  }
}

function openRoleDialog(user: UserItem): void {
  editingUser.value = user
  selectedRoles.value = user.roles.map((r) => r.role_code)
  roleDialogVisible.value = true
}

async function handleSaveRoles(): Promise<void> {
  if (!editingUser.value) return
  if (selectedRoles.value.length === 0) {
    ElMessage.warning('请至少保留一个角色')
    return
  }

  savingRoles.value = true
  try {
    await updateUserRolesApi(editingUser.value.id, [...selectedRoles.value])
    ElMessage.success(`已更新「${editingUser.value.username}」的角色`)
    roleDialogVisible.value = false
    await fetchUsers()
  } finally {
    savingRoles.value = false
  }
}

onMounted(() => {
  void fetchUsers()
})
</script>

<template>
  <el-card shadow="never">
    <div class="users-toolbar">
      <div class="users-title">系统用户管理（共 {{ users.length }} 人）</div>
      <div class="users-actions">
        <el-button type="primary" :icon="Plus" @click="openCreateDialog">
          新建用户
        </el-button>
        <el-button :icon="Refresh" @click="fetchUsers">刷新</el-button>
      </div>
    </div>

    <el-table v-loading="loading" :data="users" stripe>
      <el-table-column prop="id" label="ID" width="76" />
      <el-table-column prop="username" label="用户名" width="160" />
      <el-table-column label="角色" min-width="240">
        <template #default="{ row }">
          <div class="role-tags">
            <el-tag
              v-for="role in row.roles"
              :key="role.role_code"
              size="small"
              effect="plain"
            >
              {{ role.role_name }}
            </el-tag>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="账号状态" width="150">
        <template #default="{ row }">
          <el-switch
            :model-value="row.status === 'active'"
            :loading="switchingUserId === row.id"
            :disabled="row.id === userStore.userInfo?.id"
            active-text="启用"
            inactive-text="禁用"
            inline-prompt
            @change="(val: string | number | boolean) => handleToggleStatus(row, Boolean(val))"
          />
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="180">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="primary"
            size="small"
            @click="openRoleDialog(row)"
          >
            分配角色
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 弹窗：新建用户 -->
    <el-dialog v-model="createDialogVisible" title="新建系统用户" width="460px">
      <el-form
        ref="createFormRef"
        :model="createForm"
        :rules="createRules"
        label-width="88px"
      >
        <el-form-item label="用户名" prop="username">
          <el-input v-model="createForm.username" placeholder="登录用户名" />
        </el-form-item>
        <el-form-item label="初始密码" prop="password">
          <el-input
            v-model="createForm.password"
            type="password"
            show-password
            placeholder="至少 8 位字符"
          />
        </el-form-item>
        <el-form-item label="分配角色" prop="role_codes">
          <el-checkbox-group v-model="createForm.role_codes">
            <el-checkbox
              v-for="role in ROLE_OPTIONS"
              :key="role.code"
              :value="role.code"
            >
              {{ role.label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="creating"
          @click="handleCreateUser"
        >
          创建
        </el-button>
      </template>
    </el-dialog>

    <!-- 弹窗：分配角色 -->
    <el-dialog
      v-model="roleDialogVisible"
      :title="`分配角色 · ${editingUser?.username ?? ''}`"
      width="420px"
    >
      <el-checkbox-group v-model="selectedRoles" class="role-checkbox-group">
        <el-checkbox
          v-for="role in ROLE_OPTIONS"
          :key="role.code"
          :value="role.code"
        >
          {{ role.label }}（{{ role.code }}）
        </el-checkbox>
      </el-checkbox-group>
      <template #footer>
        <el-button @click="roleDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="savingRoles"
          @click="handleSaveRoles"
        >
          保存角色
        </el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<style scoped>
.users-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.users-title {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
}

.users-actions {
  display: flex;
  gap: 8px;
}

.role-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.role-checkbox-group {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
</style>
