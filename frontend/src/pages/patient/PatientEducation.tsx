import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowRight,
  BookmarkSimple,
  BookOpenText,
  ArrowUpRight
} from '@phosphor-icons/react'
import { Panel, Empty } from '../../components/patient/PatientUi'
import { patientApi } from '../../services/patientApi'
import { usePatient } from '../../services/PatientContext'

export default function PatientEducation() {
  const { data, catalog, busy, act } = usePatient()
  const { articleId } = useParams()
  const [category, setCategory] = useState('全部')
  const [query, setQuery] = useState('')
  const [favorites, setFavorites] = useState(false)
  const saved = new Set(data?.favorites.map((item) => item.article))
  const article = catalog?.articles.find((item) => item.id === articleId)
  async function toggle(id: string) {
    await act(
      () => patientApi('/favorites', 'POST', { article: id }),
      saved.has(id) ? '已取消收藏' : '文章已收藏'
    )
  }
  if (articleId)
    return article ? (
      <div className="pt-stack">
        <Link className="text-link" to="/patient/education">
          返回健康科普
        </Link>
        <Panel className="pt-reading">
          <span className="pt-eyebrow">{article.category}</span>
          <h1>{article.title}</h1>
          <p className="pt-caption">健康教育 · 内容参考公共卫生机构资料</p>
          {article.paragraphs.map((paragraph) => (
            <p key={paragraph}>{paragraph}</p>
          ))}
          <div className="pt-reading-source">
            <p>参考来源</p>
            <a href={article.source} target="_blank" rel="noreferrer">
              {article.sourceName}
              <ArrowUpRight size={15} />
            </a>
          </div>
          <p className="pt-caption">
            科普内容供一般了解，个人检查、治疗与护理安排请咨询医疗团队。
          </p>
          <button
            className="button button-secondary"
            disabled={busy}
            onClick={() => void toggle(article.id)}
          >
            <BookmarkSimple
              size={18}
              weight={saved.has(article.id) ? 'fill' : 'regular'}
            />
            {saved.has(article.id) ? '已收藏 · 取消收藏' : '收藏文章'}
          </button>
        </Panel>
      </div>
    ) : (
      <Empty
        title="文章不存在"
        detail="请从科普列表中选择内容。"
        to="/patient/education"
        label="返回科普"
      />
    )
  const articles =
    catalog?.articles.filter(
      (item) =>
        (category === '全部' || item.category === category) &&
        (!favorites || saved.has(item.id)) &&
        (item.title + item.summary).includes(query.trim())
    ) || []
  return (
    <div className="pt-stack">
      <div className="pt-page-heading">
        <span className="pt-eyebrow">BREAST HEALTH LIBRARY</span>
        <h1>多一点了解，多一份从容</h1>
        <p>认识乳腺健康，建立可持续的日常护理习惯。</p>
      </div>
      <Panel>
        <div className="pt-filters">
          <label>
            文章分类
            <select
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              <option>全部</option>
              {catalog?.articles.map((item) => (
                <option key={item.id}>{item.category}</option>
              ))}
            </select>
          </label>
          <label>
            搜索文章
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索标题或简介"
            />
          </label>
        </div>
        <div className="pt-tabs">
          <button aria-pressed={!favorites} onClick={() => setFavorites(false)}>
            全部文章
          </button>
          <button aria-pressed={favorites} onClick={() => setFavorites(true)}>
            我的收藏 · {saved.size}
          </button>
        </div>
      </Panel>
      <div className="pt-education-grid">
        {articles.map((item, index) => (
          <Panel className="pt-education-card" key={item.id}>
            <span className={'pt-education-art tone-' + (index % 3)}>
              <BookOpenText size={42} />
            </span>
            <span className="pt-eyebrow">{item.category}</span>
            <h2>{item.title}</h2>
            <p>{item.summary}</p>
            <div className="pt-between">
              <Link className="text-link" to={'/patient/education/' + item.id}>
                阅读文章
                <ArrowRight size={16} />
              </Link>
              <button
                className="icon-button"
                aria-label={
                  saved.has(item.id)
                    ? '取消收藏 ' + item.title
                    : '收藏 ' + item.title
                }
                disabled={busy}
                onClick={() => void toggle(item.id)}
              >
                <BookmarkSimple
                  size={21}
                  weight={saved.has(item.id) ? 'fill' : 'regular'}
                />
              </button>
            </div>
          </Panel>
        ))}
      </div>
      {!articles.length && (
        <Empty title="暂无匹配文章" detail="试试调整分类、搜索词或收藏筛选。" />
      )}
    </div>
  )
}
