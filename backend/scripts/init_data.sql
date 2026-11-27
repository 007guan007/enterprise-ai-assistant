-- ============================================================
-- 企业级智能知识库与业务助手系统 - 演示初始化数据
-- 数据库：enterprise_ai_assistant
-- 说明：
--   1. 所有插入均可重复执行，不会覆盖已有用户或业务数据。
--   2. 密码使用 Argon2id 哈希，禁止明文存储。
--   3. 演示账号统一密码：Passw0rd@2026
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. 部门
-- ------------------------------------------------------------
INSERT INTO business.departments (department_name)
VALUES
    ('技术部'),
    ('产品部'),
    ('人事部'),
    ('财务部')
ON CONFLICT (department_name) DO NOTHING;

-- ------------------------------------------------------------
-- 2. 角色
-- ------------------------------------------------------------
INSERT INTO business.roles (role_name, role_code, description)
VALUES
    ('系统管理员', 'SYSTEM_ADMIN', '管理系统用户、角色和系统配置'),
    ('知识库管理员', 'KNOWLEDGE_ADMIN', '管理知识库和文档'),
    ('人事专员', 'HR', '审批请假申请和报销申请'),
    ('普通员工', 'EMPLOYEE', '使用智能助手并查询本人业务信息')
ON CONFLICT (role_code) DO NOTHING;

-- ------------------------------------------------------------
-- 3. 用户（Argon2id 哈希，统一密码 Passw0rd@2026）
-- ------------------------------------------------------------
INSERT INTO business.users (username, password_hash, status)
VALUES
    ('admin',    '$argon2id$v=19$m=65536,t=3,p=4$InC32Gw+CTDJq6cmeEwYxQ$2SS3XSOIiqcOGuq2i9WUZjNUhMmw6dMo1kfcpr/eD9s', 'active'),
    ('kbadmin',  '$argon2id$v=19$m=65536,t=3,p=4$+wkW/jd7adnNe3E0rlOvNQ$bLRC+nEJlQH+xWp2wVFjqxFhqxFR+RjUPi6X5Zp4VWI', 'active'),
    ('zhangsan', '$argon2id$v=19$m=65536,t=3,p=4$ULGS77uszjy7oWEuXbHpHA$Ga5KiRYeYER6W9lcrOfnaw/pyyO3Rce0ZY49w0MP+3I', 'active'),
    ('wangwu',   '$argon2id$v=19$m=65536,t=3,p=4$WVr89bsHyAI1W+OjyvuL0w$/vGPvcpDEjdYPgZQFCuhedRrmF2toU4PtMG6k7+n+LQ', 'active'),
    ('zhaoliu',  '$argon2id$v=19$m=65536,t=3,p=4$v6iQSkaAilLT3niPpLgPVA$qoRPry1dXv8t8erawPPFm7jAxmB+sphv+2AusJgjCsI', 'active')
ON CONFLICT (username) DO NOTHING;

-- ------------------------------------------------------------
-- 4. 员工资料
-- ------------------------------------------------------------
INSERT INTO business.employees
    (user_id, employee_no, name, department_id, position, hire_date)
SELECT u.id, v.employee_no, v.name, d.id, v.position, v.hire_date
FROM (VALUES
    ('admin',    'EMP2026001', '系统管理员',   '技术部', '系统管理员', DATE '2023-01-09'),
    ('kbadmin',  'EMP2026002', '知识库管理员', '产品部', '知识库管理员', DATE '2023-03-01'),
    ('zhangsan', 'EMP2026003', '张三',         '技术部', '后端工程师', DATE '2024-07-01'),
    ('wangwu',   'EMP2026004', '王五',         '人事部', '人事专员', DATE '2025-02-17'),
    ('zhaoliu',  'EMP2026005', '赵六',         '财务部', '财务专员', DATE '2024-11-04')
) AS v(username, employee_no, name, department_name, position, hire_date)
JOIN business.users u ON u.username = v.username
JOIN business.departments d ON d.department_name = v.department_name
ON CONFLICT DO NOTHING;

-- ------------------------------------------------------------
-- 5. 用户角色关联
-- ------------------------------------------------------------
INSERT INTO business.user_roles (user_id, role_id)
SELECT u.id, r.id
FROM (VALUES
    ('admin',    'SYSTEM_ADMIN'),
    ('kbadmin',  'KNOWLEDGE_ADMIN'),
    ('zhangsan', 'EMPLOYEE'),
    ('wangwu',   'HR'),
    ('zhaoliu',  'EMPLOYEE')
) AS v(username, role_code)
JOIN business.users u ON u.username = v.username
JOIN business.roles r ON r.role_code = v.role_code
ON CONFLICT DO NOTHING;

-- ------------------------------------------------------------
-- 6. 2026 年年假余额（remaining_days = total_days - used_days）
--    张三已有 2 天年假审批通过，王五已有 1 天年假审批通过。
-- ------------------------------------------------------------
INSERT INTO business.leave_balances
    (employee_id, year, total_days, used_days, remaining_days)
SELECT e.id, 2026, v.total_days, v.used_days, v.total_days - v.used_days
FROM (VALUES
    ('EMP2026001', 10.00, 0.00),
    ('EMP2026002', 10.00, 0.00),
    ('EMP2026003', 10.00, 2.00),
    ('EMP2026004', 10.00, 1.00),
    ('EMP2026005', 10.00, 0.00)
) AS v(employee_no, total_days, used_days)
JOIN business.employees e ON e.employee_no = v.employee_no
ON CONFLICT (employee_id, year) DO NOTHING;

-- ------------------------------------------------------------
-- 7. 请假申请
-- ------------------------------------------------------------
INSERT INTO business.leave_applications
    (employee_id, leave_type, start_date, end_date, days, reason, status)
SELECT e.id, v.leave_type, v.start_date, v.end_date, v.days, v.reason, v.status
FROM (VALUES
    ('EMP2026003', 'annual', DATE '2026-03-02', DATE '2026-03-03', 2.00, '家庭事务',  'approved'),
    ('EMP2026004', 'annual', DATE '2026-04-13', DATE '2026-04-13', 1.00, '个人事务',  'approved'),
    ('EMP2026005', 'sick',   DATE '2026-05-11', DATE '2026-05-12', 2.00, '身体不适',  'pending')
) AS v(employee_no, leave_type, start_date, end_date, days, reason, status)
JOIN business.employees e ON e.employee_no = v.employee_no
WHERE NOT EXISTS (
    SELECT 1
    FROM business.leave_applications la
    WHERE la.employee_id = e.id
      AND la.leave_type = v.leave_type
      AND la.start_date = v.start_date
);

-- ------------------------------------------------------------
-- 8. 请假审批记录（仅已审批的申请）
-- ------------------------------------------------------------
INSERT INTO business.leave_approvals
    (application_id, approver_id, approval_level, result, comment)
SELECT la.id, u.id, 1, 'approved', '同意'
FROM (VALUES
    ('EMP2026003', DATE '2026-03-02'),
    ('EMP2026004', DATE '2026-04-13')
) AS v(employee_no, start_date)
JOIN business.employees e ON e.employee_no = v.employee_no
JOIN business.leave_applications la
    ON la.employee_id = e.id
   AND la.start_date = v.start_date
JOIN business.users u ON u.username = 'admin'
WHERE NOT EXISTS (
    SELECT 1
    FROM business.leave_approvals a
    WHERE a.application_id = la.id
      AND a.approval_level = 1
);

-- ------------------------------------------------------------
-- 9. 报销申请
-- ------------------------------------------------------------
INSERT INTO business.reimbursement_applications
    (employee_id, reimbursement_type, amount, description, status)
SELECT e.id, v.reimbursement_type, v.amount, v.description, v.status
FROM (VALUES
    ('EMP2026003', 'travel', 1200.50, '出差上海高铁及住宿费用', 'approved'),
    ('EMP2026004', 'office',  350.00, '购买部门办公用品',       'pending'),
    ('EMP2026005', 'meal',     88.80, '项目加班餐费',           'paid')
) AS v(employee_no, reimbursement_type, amount, description, status)
JOIN business.employees e ON e.employee_no = v.employee_no
WHERE NOT EXISTS (
    SELECT 1
    FROM business.reimbursement_applications ra
    WHERE ra.employee_id = e.id
      AND ra.reimbursement_type = v.reimbursement_type
      AND ra.amount = v.amount
      AND ra.description = v.description
);

-- ------------------------------------------------------------
-- 10. 报销审批记录
-- ------------------------------------------------------------
INSERT INTO business.reimbursement_approvals
    (application_id, approver_id, approval_level, result, comment)
SELECT ra.id, u.id, 1, 'approved', '同意报销'
FROM (VALUES
    ('EMP2026003', 'travel', 1200.50, '出差上海高铁及住宿费用'),
    ('EMP2026005', 'meal',     88.80, '项目加班餐费')
) AS v(employee_no, reimbursement_type, amount, description)
JOIN business.employees e ON e.employee_no = v.employee_no
JOIN business.reimbursement_applications ra
    ON ra.employee_id = e.id
   AND ra.reimbursement_type = v.reimbursement_type
   AND ra.amount = v.amount
   AND ra.description = v.description
JOIN business.users u ON u.username = 'admin'
WHERE NOT EXISTS (
    SELECT 1
    FROM business.reimbursement_approvals a
    WHERE a.application_id = ra.id
      AND a.approval_level = 1
);

-- ------------------------------------------------------------
-- 11. 演示知识库
-- ------------------------------------------------------------
INSERT INTO business.knowledge_bases (name, description, created_by)
SELECT '公司制度与业务知识库', '存放公司规章制度、人事流程与业务规范文档', u.id
FROM business.users u
WHERE u.username = 'kbadmin'
  AND NOT EXISTS (
      SELECT 1
      FROM business.knowledge_bases kb
      WHERE kb.name = '公司制度与业务知识库'
        AND kb.created_by = u.id
  );

-- documents：不插入虚假文件记录
-- chat_messages：不伪造 AI 对话记录

-- ------------------------------------------------------------
-- 12. 角色升级：王五由普通员工调整为人事专员
--     兼容已初始化过的库（第 5 段是 ON CONFLICT DO NOTHING，
--     旧库里王五已有的 EMPLOYEE 关联不会被自动替换）
-- ------------------------------------------------------------
DELETE FROM business.user_roles
WHERE user_id = (SELECT id FROM business.users WHERE username = 'wangwu')
  AND role_id = (SELECT id FROM business.roles WHERE role_code = 'EMPLOYEE');

INSERT INTO business.user_roles (user_id, role_id)
SELECT u.id, r.id
FROM business.users u
JOIN business.roles r ON r.role_code = 'HR'
WHERE u.username = 'wangwu'
ON CONFLICT DO NOTHING;

COMMIT;
