import request from './request'

export async function loadDocumentPersonnel(role) {
  const response = await request.get('/admin/directory/document-personnel', { params: { role } })
  if (!response?.success || !Array.isArray(response.employees)) {
    throw new Error(response?.message || '单据人员加载失败')
  }
  return response.employees
}
