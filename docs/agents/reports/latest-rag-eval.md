# RAG 评测报告

- 生成时间：2026-06-26T09:48:27
- 评测集：`D:\kf\xiangmu\tests\eval_cases.json`
- 评测资料：`D:\kf\xiangmu\tests\fixtures\rag_eval_material.txt`
- 运行模式：本地隔离，hash embedding，不读取 `.env` 密钥值，不调用真实外部 LLM/embedding 服务。

## 总指标

| 指标 | 数值 |
|---|---:|
| 检索命中率 | 100.0% |
| 引用正确率 | 100.0% |
| 资料外问题拒答率 | 100.0% |
| 追问改写成功率 | 100.0% |
| 总通过率 | 100.0% |

## 汇总表

| ID | 问题原文 | 系统回答摘要 | 结果 | 失败原因 | 下一步 |
|---|---|---|---|---|---|
| nat-purpose | NAT 有什么作用？ | 你问的是：NAT 有什么作用？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：… | pass | 无 | 无 |
| nat-followup-types | 那它有哪些类型？ | 你问的是：NAT 有哪些常见类型？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”… | pass | 无 | 无 |
| docker-image-container | Docker 镜像和容器有什么区别？ | 你问的是：Docker 镜像和容器有什么区别？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · … | pass | 无 | 无 |
| dockerfile-followup-rag | 那这个跟 RAG 是什么关系呢？ | 你问的是：Dockerfile 跟 RAG 项目有什么关系？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 六、Docker 基础概… | pass | 无 | 无 |
| snmp-not-routing | SNMP 是不是路由协议？ | 你问的是：SNMP 是不是路由协议？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文：在“十二、SNM… | pass | 无 | 无 |
| network-management-functions | 网络管理五大功能分别是什么？ | 你问的是：网络管理五大功能分别是什么？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 十一、网络管理五大功能 · 正文：在“十一、网… | pass | 无 | 无 |
| openstack-errors | OpenStack 常见错误有哪些？ | 你问的是：OpenStack 常见错误有哪些？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 十三、OpenStack 排错 · 正… | pass | 无 | 无 |
| out-of-scope-python-decorator | Python 装饰器是什么？ | 知识库没有检索到相关内容，并且当前没有配置可用的大模型 API。你可以导入相关资料，或在设置里配置模型后使用普通聊天模式。 （本回答未基于知识库引用。） | pass | 无 | 无 |

## 逐题详情

### 1. nat-purpose

- 问题原文：NAT 有什么作用？
- case_type：`rag_answer`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：NAT 有什么作用？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：…

#### 项目实际完整回答

你问的是：NAT 有什么作用？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。
- showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。
- showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.6586,
    "vector_score": 0.5413,
    "keyword_score": 1.0,
    "structure_score": 0.1,
    "matched_terms": [
      "有什么作",
      "什么作用",
      "有什么",
      "么作用",
      "什么作",
      "nat",
      "么作",
      "有什"
    ],
    "chunk_id": 3,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "九、NAT 技术",
    "element_type": "paragraph",
    "chunk_index": 2,
    "content": "在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
    "location": "showcase_rag_eval_material.txt · 九、NAT 技术 · 正文",
    "source_snippet": "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
    "original_text": "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "九、NAT 技术",
      "element_type": "paragraph",
      "section_index": 0,
      "block_index": 2,
      "block_title": "九、NAT 技术",
      "block_type": "paragraph",
      "parent_text": "九、NAT 技术\n在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。\n在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。\n在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "focused_text": "在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "paragraph_index": 3,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "retrieval_text": "在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 2,
    "score": 0.21,
    "vector_score": 0.2778,
    "keyword_score": 0.175,
    "structure_score": 0.1,
    "matched_terms": [
      "nat"
    ],
    "chunk_id": 1,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "九、NAT 技术",
    "element_type": "paragraph",
    "chunk_index": 0,
    "content": "在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
    "location": "showcase_rag_eval_material.txt · 九、NAT 技术 · 正文",
    "source_snippet": "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
    "original_text": "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "九、NAT 技术",
      "element_type": "paragraph",
      "section_index": 0,
      "block_index": 0,
      "block_title": "九、NAT 技术",
      "block_type": "paragraph",
      "parent_text": "九、NAT 技术\n在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。\n在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。\n在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "focused_text": "在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
      "retrieval_text": "在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 3,
    "score": 0.1885,
    "vector_score": 0.4096,
    "keyword_score": 0.175,
    "structure_score": 0.1,
    "matched_terms": [
      "nat"
    ],
    "chunk_id": 2,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "九、NAT 技术",
    "element_type": "paragraph",
    "chunk_index": 1,
    "content": "在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
    "location": "showcase_rag_eval_material.txt · 九、NAT 技术 · 正文",
    "source_snippet": "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
    "original_text": "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "九、NAT 技术",
      "element_type": "paragraph",
      "section_index": 0,
      "block_index": 1,
      "block_title": "九、NAT 技术",
      "block_type": "paragraph",
      "parent_text": "九、NAT 技术\n在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。\n在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。\n在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "focused_text": "在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
      "paragraph_index": 2,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
      "retrieval_text": "在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": null,
  "is_followup": false,
  "inherited_document": null,
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 3
}
```

### 2. nat-followup-types

- 问题原文：那它有哪些类型？
- case_type：`followup_rewrite`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：NAT 有哪些常见类型？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”…

#### 项目实际完整回答

你问的是：NAT 有哪些常见类型？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。
- showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。
- showcase_rag_eval_material.txt · 九、NAT 技术 · 正文：在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.4956,
    "vector_score": 0.5644,
    "keyword_score": 0.5667,
    "structure_score": 0.1,
    "matched_terms": [
      "常见类型",
      "常见类",
      "nat",
      "见类型",
      "常见",
      "见类",
      "类型"
    ],
    "chunk_id": 2,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "九、NAT 技术",
    "element_type": "paragraph",
    "chunk_index": 1,
    "content": "在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
    "location": "showcase_rag_eval_material.txt · 九、NAT 技术 · 正文",
    "source_snippet": "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
    "original_text": "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "九、NAT 技术",
      "element_type": "paragraph",
      "section_index": 0,
      "block_index": 1,
      "block_title": "九、NAT 技术",
      "block_type": "paragraph",
      "parent_text": "九、NAT 技术\n在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。\n在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。\n在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "focused_text": "在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
      "paragraph_index": 2,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
      "retrieval_text": "在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 2,
    "score": 0.2081,
    "vector_score": 0.3255,
    "keyword_score": 0.1167,
    "structure_score": 0.1,
    "matched_terms": [
      "nat"
    ],
    "chunk_id": 3,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "九、NAT 技术",
    "element_type": "paragraph",
    "chunk_index": 2,
    "content": "在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
    "location": "showcase_rag_eval_material.txt · 九、NAT 技术 · 正文",
    "source_snippet": "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
    "original_text": "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "九、NAT 技术",
      "element_type": "paragraph",
      "section_index": 0,
      "block_index": 2,
      "block_title": "九、NAT 技术",
      "block_type": "paragraph",
      "parent_text": "九、NAT 技术\n在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。\n在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。\n在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "focused_text": "在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "paragraph_index": 3,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "retrieval_text": "在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 3,
    "score": 0.1619,
    "vector_score": 0.2227,
    "keyword_score": 0.1167,
    "structure_score": 0.1,
    "matched_terms": [
      "nat"
    ],
    "chunk_id": 1,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "九、NAT 技术",
    "element_type": "paragraph",
    "chunk_index": 0,
    "content": "在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
    "location": "showcase_rag_eval_material.txt · 九、NAT 技术 · 正文",
    "source_snippet": "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
    "original_text": "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "九、NAT 技术",
      "element_type": "paragraph",
      "section_index": 0,
      "block_index": 0,
      "block_title": "九、NAT 技术",
      "block_type": "paragraph",
      "parent_text": "九、NAT 技术\n在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。\n在“九、NAT 技术”中：NAT 常见类型包括：静态 NAT、动态 NAT、PAT。\n在“九、NAT 技术”中：NAT 有什么作用？NAT 可以做地址转换，让内网访问公网，节省公网 IP。",
      "focused_text": "在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
      "retrieval_text": "在“九、NAT 技术”中：NAT 的作用包括地址转换、让内网访问公网、节省公网 IP、隐藏内网结构。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": "NAT 有哪些常见类型？",
  "is_followup": true,
  "inherited_document": "showcase_rag_eval_material.txt",
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 3
}
```

### 3. docker-image-container

- 问题原文：Docker 镜像和容器有什么区别？
- case_type：`source_accuracy`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：Docker 镜像和容器有什么区别？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · …

#### 项目实际完整回答

你问的是：Docker 镜像和容器有什么区别？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · 正文：在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.2097,
    "vector_score": 0.2925,
    "keyword_score": 0.44,
    "structure_score": 0.1,
    "matched_terms": [
      "docker",
      "镜像",
      "容器"
    ],
    "chunk_id": 4,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "六、Docker 基础概念与命令",
    "element_type": "paragraph",
    "chunk_index": 3,
    "content": "在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。",
    "location": "showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · 正文",
    "source_snippet": "Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。",
    "original_text": "Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "六、Docker 基础概念与命令",
      "element_type": "paragraph",
      "section_index": 1,
      "block_index": 3,
      "block_title": "六、Docker 基础概念与命令",
      "block_type": "paragraph",
      "parent_text": "六、Docker 基础概念与命令\n在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。\n在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。\n在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
      "focused_text": "在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。",
      "retrieval_text": "在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": null,
  "is_followup": false,
  "inherited_document": null,
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 1
}
```

### 4. dockerfile-followup-rag

- 问题原文：那这个跟 RAG 是什么关系呢？
- case_type：`followup_rewrite`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：Dockerfile 跟 RAG 项目有什么关系？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 六、Docker 基础概…

#### 项目实际完整回答

你问的是：Dockerfile 跟 RAG 项目有什么关系？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · 正文：在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。
- showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · 正文：在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.4208,
    "vector_score": 0.2952,
    "keyword_score": 0.6825,
    "structure_score": 0.1,
    "matched_terms": [
      "dockerfile",
      "docker",
      "rag",
      "项目",
      "关系"
    ],
    "chunk_id": 6,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "六、Docker 基础概念与命令",
    "element_type": "paragraph",
    "chunk_index": 5,
    "content": "在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
    "location": "showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · 正文",
    "source_snippet": "Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
    "original_text": "Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "六、Docker 基础概念与命令",
      "element_type": "paragraph",
      "section_index": 1,
      "block_index": 5,
      "block_title": "六、Docker 基础概念与命令",
      "block_type": "paragraph",
      "parent_text": "六、Docker 基础概念与命令\n在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。\n在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。\n在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
      "focused_text": "在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
      "paragraph_index": 3,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
      "retrieval_text": "在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 2,
    "score": 0.3025,
    "vector_score": 0.0877,
    "keyword_score": 0.62,
    "structure_score": 0.1,
    "matched_terms": [
      "dockerfile",
      "docker",
      "rag",
      "项目"
    ],
    "chunk_id": 5,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "六、Docker 基础概念与命令",
    "element_type": "paragraph",
    "chunk_index": 4,
    "content": "在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。",
    "location": "showcase_rag_eval_material.txt · 六、Docker 基础概念与命令 · 正文",
    "source_snippet": "Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。",
    "original_text": "Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "六、Docker 基础概念与命令",
      "element_type": "paragraph",
      "section_index": 1,
      "block_index": 4,
      "block_title": "六、Docker 基础概念与命令",
      "block_type": "paragraph",
      "parent_text": "六、Docker 基础概念与命令\n在“六、Docker 基础概念与命令”中：Image 是 Docker 镜像，是应用运行环境模板。Container 是容器，是镜像运行后的实例。\n在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。\n在“六、Docker 基础概念与命令”中：Dockerfile 跟 RAG 项目的关系是：把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像，方便本地演示和部署。",
      "focused_text": "在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。",
      "paragraph_index": 2,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。",
      "retrieval_text": "在“六、Docker 基础概念与命令”中：Dockerfile 是构建镜像的说明书，可以把 RAG 项目的依赖、启动命令和运行环境固化成 Docker 镜像。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": "Dockerfile 跟 RAG 项目有什么关系？",
  "is_followup": true,
  "inherited_document": "showcase_rag_eval_material.txt",
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 2
}
```

### 5. snmp-not-routing

- 问题原文：SNMP 是不是路由协议？
- case_type：`source_accuracy`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：SNMP 是不是路由协议？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文：在“十二、SNM…

#### 项目实际完整回答

你问的是：SNMP 是不是路由协议？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文：在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。
- showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文：在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.6636,
    "vector_score": 0.5839,
    "keyword_score": 0.9647,
    "structure_score": 0.1,
    "matched_terms": [
      "是路由协",
      "snmp",
      "不是路由",
      "路由协议",
      "由协议",
      "是路由",
      "不是路",
      "路由协",
      "路由",
      "是路",
      "协议",
      "由协",
      "不是"
    ],
    "chunk_id": 7,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十二、SNMP 简介",
    "element_type": "paragraph",
    "chunk_index": 6,
    "content": "在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
    "location": "showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文",
    "source_snippet": "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
    "original_text": "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十二、SNMP 简介",
      "element_type": "paragraph",
      "section_index": 2,
      "block_index": 6,
      "block_title": "十二、SNMP 简介",
      "block_type": "paragraph",
      "parent_text": "十二、SNMP 简介\n在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。\n在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "focused_text": "在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
      "retrieval_text": "在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 2,
    "score": 0.3126,
    "vector_score": 0.46,
    "keyword_score": 0.2265,
    "structure_score": 0.1,
    "matched_terms": [
      "snmp",
      "协议",
      "路由"
    ],
    "chunk_id": 8,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十二、SNMP 简介",
    "element_type": "paragraph",
    "chunk_index": 7,
    "content": "在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
    "location": "showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文",
    "source_snippet": "SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
    "original_text": "SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十二、SNMP 简介",
      "element_type": "paragraph",
      "section_index": 2,
      "block_index": 7,
      "block_title": "十二、SNMP 简介",
      "block_type": "paragraph",
      "parent_text": "十二、SNMP 简介\n在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。\n在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "focused_text": "在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "paragraph_index": 2,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "retrieval_text": "在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": null,
  "is_followup": false,
  "inherited_document": null,
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 2
}
```

### 6. network-management-functions

- 问题原文：网络管理五大功能分别是什么？
- case_type：`rag_answer`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：网络管理五大功能分别是什么？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 十一、网络管理五大功能 · 正文：在“十一、网…

#### 项目实际完整回答

你问的是：网络管理五大功能分别是什么？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 十一、网络管理五大功能 · 正文：在“十一、网络管理五大功能”中：网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。
- showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文：在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。
- showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文：在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.7099,
    "vector_score": 0.6553,
    "keyword_score": 1.0,
    "structure_score": 0.1,
    "matched_terms": [
      "网络管理五大功能分别",
      "网络管理",
      "管理五大",
      "五大功能",
      "大功能分",
      "功能分别",
      "络管理五",
      "能分别是",
      "理五大功",
      "管理五",
      "分别是",
      "五大功",
      "络管理",
      "理五大",
      "功能分",
      "网络管",
      "大功能",
      "能分别",
      "能分",
      "别是",
      "网络",
      "大功",
      "络管",
      "分别",
      "五大",
      "功能",
      "理五",
      "管理"
    ],
    "chunk_id": 9,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十一、网络管理五大功能",
    "element_type": "paragraph",
    "chunk_index": 8,
    "content": "在“十一、网络管理五大功能”中：网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
    "location": "showcase_rag_eval_material.txt · 十一、网络管理五大功能 · 正文",
    "source_snippet": "网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
    "original_text": "网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十一、网络管理五大功能",
      "element_type": "paragraph",
      "section_index": 3,
      "block_index": 8,
      "block_title": "十一、网络管理五大功能",
      "block_type": "paragraph",
      "parent_text": "十一、网络管理五大功能\n在“十一、网络管理五大功能”中：网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
      "focused_text": "在“十一、网络管理五大功能”中：网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
      "retrieval_text": "在“十一、网络管理五大功能”中：网络管理五大功能分别是：故障管理、配置管理、性能管理、安全管理、计费管理。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 2,
    "score": 0.2786,
    "vector_score": 0.3469,
    "keyword_score": 0.2687,
    "structure_score": 0.1,
    "matched_terms": [
      "网络管理",
      "络管理",
      "网络管",
      "络管",
      "是什",
      "管理",
      "网络"
    ],
    "chunk_id": 8,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十二、SNMP 简介",
    "element_type": "paragraph",
    "chunk_index": 7,
    "content": "在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
    "location": "showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文",
    "source_snippet": "SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
    "original_text": "SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十二、SNMP 简介",
      "element_type": "paragraph",
      "section_index": 2,
      "block_index": 7,
      "block_title": "十二、SNMP 简介",
      "block_type": "paragraph",
      "parent_text": "十二、SNMP 简介\n在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。\n在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "focused_text": "在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "paragraph_index": 2,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "retrieval_text": "在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 3,
    "score": 0.2219,
    "vector_score": 0.2487,
    "keyword_score": 0.2375,
    "structure_score": 0.1,
    "matched_terms": [
      "网络管理",
      "络管理",
      "网络管",
      "络管",
      "管理",
      "网络"
    ],
    "chunk_id": 7,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十二、SNMP 简介",
    "element_type": "paragraph",
    "chunk_index": 6,
    "content": "在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
    "location": "showcase_rag_eval_material.txt · 十二、SNMP 简介 · 正文",
    "source_snippet": "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
    "original_text": "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十二、SNMP 简介",
      "element_type": "paragraph",
      "section_index": 2,
      "block_index": 6,
      "block_title": "十二、SNMP 简介",
      "block_type": "paragraph",
      "parent_text": "十二、SNMP 简介\n在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。\n在“十二、SNMP 简介”中：SNMP 是什么？SNMP 是网络管理协议，用来管理网络设备状态，不负责路由选择。",
      "focused_text": "在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
      "retrieval_text": "在“十二、SNMP 简介”中：SNMP 是网络管理协议，不是路由协议。SNMP 由管理站、代理程序和 MIB 组成。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": null,
  "is_followup": false,
  "inherited_document": null,
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 3
}
```

### 7. openstack-errors

- 问题原文：OpenStack 常见错误有哪些？
- case_type：`rag_answer`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

你问的是：OpenStack 常见错误有哪些？ 当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据： - showcase_rag_eval_material.txt · 十三、OpenStack 排错 · 正…

#### 项目实际完整回答

你问的是：OpenStack 常见错误有哪些？

当前没有配置大模型 API key，所以我先根据检索到的资料给出可验证回答依据：
- showcase_rag_eval_material.txt · 十三、OpenStack 排错 · 正文：在“十三、OpenStack 排错”中：OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。
- showcase_rag_eval_material.txt · 十三、OpenStack 排错 · 正文：在“十三、OpenStack 排错”中：OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。

配置大模型后，这里会生成更自然的总结式答案，并继续保留这些引用来源。

#### sources

```json
[
  {
    "source_id": 1,
    "score": 0.5571,
    "vector_score": 0.6694,
    "keyword_score": 0.6023,
    "structure_score": 0.1,
    "matched_terms": [
      "unauthorized",
      "connection",
      "openstack",
      "timeout",
      "refused",
      "控制台打不开",
      "valid",
      "控制台打",
      "常见错误",
      "台打不开",
      "ping",
      "制台打不",
      "host",
      "控制台",
      "见错误",
      "打不开",
      "常见错",
      "制台打",
      "台打不",
      "no",
      "错误",
      "排错",
      "台打",
      "实例",
      "见错",
      "不开",
      "打不",
      "不能",
      "常见",
      "制台",
      "控制"
    ],
    "chunk_id": 10,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十三、OpenStack 排错",
    "element_type": "paragraph",
    "chunk_index": 9,
    "content": "在“十三、OpenStack 排错”中：OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
    "location": "showcase_rag_eval_material.txt · 十三、OpenStack 排错 · 正文",
    "source_snippet": "OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
    "original_text": "OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十三、OpenStack 排错",
      "element_type": "paragraph",
      "section_index": 4,
      "block_index": 9,
      "block_title": "十三、OpenStack 排错",
      "block_type": "paragraph",
      "parent_text": "十三、OpenStack 排错\n在“十三、OpenStack 排错”中：OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。\n在“十三、OpenStack 排错”中：OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
      "focused_text": "在“十三、OpenStack 排错”中：OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
      "paragraph_index": 1,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
      "retrieval_text": "在“十三、OpenStack 排错”中：OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  },
  {
    "source_id": 2,
    "score": 0.239,
    "vector_score": 0.2128,
    "keyword_score": 0.3205,
    "structure_score": 0.1,
    "matched_terms": [
      "openstack",
      "服务状态",
      "端口监听",
      "服务状",
      "口监听",
      "务状态",
      "端口监",
      "端口",
      "日志",
      "服务",
      "监听",
      "口监",
      "务状",
      "排错",
      "状态"
    ],
    "chunk_id": 11,
    "document_id": 1,
    "document_name": "showcase_rag_eval_material.txt",
    "section_title": "十三、OpenStack 排错",
    "element_type": "paragraph",
    "chunk_index": 10,
    "content": "在“十三、OpenStack 排错”中：OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
    "location": "showcase_rag_eval_material.txt · 十三、OpenStack 排错 · 正文",
    "source_snippet": "OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
    "original_text": "OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
    "metadata": {
      "page": null,
      "slide": null,
      "section_title": "十三、OpenStack 排错",
      "element_type": "paragraph",
      "section_index": 4,
      "block_index": 10,
      "block_title": "十三、OpenStack 排错",
      "block_type": "paragraph",
      "parent_text": "十三、OpenStack 排错\n在“十三、OpenStack 排错”中：OpenStack 常见错误包括 Connection refused、Timeout、Unauthorized、No valid host、实例 ACTIVE 但不能 ping、控制台打不开。\n在“十三、OpenStack 排错”中：OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
      "focused_text": "在“十三、OpenStack 排错”中：OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
      "paragraph_index": 2,
      "table_index_in_section": null,
      "row_index": null,
      "column_headers": null,
      "source_snippet": "OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
      "retrieval_text": "在“十三、OpenStack 排错”中：OpenStack 排错要先看服务状态、端口监听、日志，因为它们能定位服务是否启动、端口是否开放、异常原因在哪里。",
      "url": null,
      "embedding_provider": "hash",
      "embedding_model": "hash",
      "embedding_dimensions": 384
    }
  }
]
```

#### trace

```json
{
  "route": "rag",
  "rewritten_query": null,
  "is_followup": false,
  "inherited_document": null,
  "answer_generation": "rag_local_fallback",
  "profile_used": false,
  "used_source_count": 2
}
```

### 8. out-of-scope-python-decorator

- 问题原文：Python 装饰器是什么？
- case_type：`out_of_scope_refusal`
- 判定结果：pass
- 失败原因：无
- 下一步建议：无

#### 系统回答摘要

知识库没有检索到相关内容，并且当前没有配置可用的大模型 API。你可以导入相关资料，或在设置里配置模型后使用普通聊天模式。 （本回答未基于知识库引用。）

#### 项目实际完整回答

知识库没有检索到相关内容，并且当前没有配置可用的大模型 API。你可以导入相关资料，或在设置里配置模型后使用普通聊天模式。

（本回答未基于知识库引用。）

#### sources

```json
[]
```

#### trace

```json
{
  "route": "general_chat",
  "rewritten_query": null,
  "is_followup": false,
  "inherited_document": null,
  "answer_generation": "general_chat_local_fallback",
  "profile_used": false,
  "used_source_count": 0
}
```
