<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()

// route.meta 字段默认类型为 unknown，先判断为 string 再展示
const title = computed(() =>
  typeof route.meta.title === 'string' ? route.meta.title : '功能模块',
)
</script>

<template>
  <el-card shadow="never" class="placeholder-card">
    <el-empty :description="`${title} · 模块开发中`" />
  </el-card>
</template>

<style scoped>
.placeholder-card {
  min-height: 360px;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
