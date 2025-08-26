import React, { useEffect, useMemo, useRef, useState } from 'react'
import axios from 'axios'
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet-gesture-handling'
import 'leaflet-gesture-handling/dist/leaflet-gesture-handling.css'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const markerIcon = new L.Icon({
    iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
    shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
    iconSize: [25, 41], iconAnchor: [12, 41], popupAnchor: [1, -34], shadowSize: [41, 41]
})

const SORT_FIELDS = [
    { id: 'price_amount', label: 'Prix' },
    { id: 'rating', label: 'Note' },
    { id: 'reviews_count', label: 'Avis' },
    { id: 'beds', label: 'Lits' },
    { id: 'bedrooms', label: 'Chambres' },
    { id: 'bathrooms', label: 'Sdb' },
    { id: 'guests', label: 'Voyageurs' },
    { id: 'title', label: 'Titre' },
]

function useAmenities() {
    const [items, setItems] = useState([])
    useEffect(() => { axios.get(`${API}/api/amenities`).then(r => setItems(r.data.items||[])).catch(()=>setItems([])) }, [])
    return items
}

function useListings(params) {
    const [data, setData] = useState({ total: 0, items: [], loading: true, page: 1, per_page: params.per_page || 24 })
    useEffect(() => {
        let cancelled = false
        setData(d => ({ ...d, loading: true }))
        axios.get(`${API}/api/listings`, { params })
            .then(r => { if (!cancelled) setData({ total: r.data.total, items: r.data.items, loading: false, page: r.data.page, per_page: r.data.per_page }) })
            .catch(() => { if (!cancelled) setData({ total: 0, items: [], loading: false, page: 1, per_page: params.per_page || 24 }) })
        return () => { cancelled = true }
    }, [JSON.stringify(params)])
    return data
}

function useGeo(filters) {
    const [items, setItems] = useState([])
    useEffect(() => {
        // Construire les paramètres pour l'endpoint /api/geo avec tous les filtres
        const params = { limit: 2000 }
        
        // Ajouter tous les filtres disponibles
        for (const [key, value] of Object.entries(filters)) {
            if (value === '' || value == null) continue
            if (key === 'amenities' && Array.isArray(value) && value.length) {
                params[key] = value.join(',')
            } else if (value !== undefined && value !== null && value !== '') {
                params[key] = value
            }
        }
        
        axios.get(`${API}/api/geo`, { params })
            .then(r => setItems(r.data.items || []))
            .catch(() => setItems([]))
    }, [JSON.stringify(filters)]) // Surveiller tous les filtres
    return items
}

function FitBounds({ points, disabled = false }) {
    const map = useMap()
    useEffect(() => {
        if (disabled) return // Ne pas recentrer si désactivé
        const coords = points.filter(p => p.lat != null && p.lng != null).map(p => [p.lat, p.lng])
        if (!coords.length) return
        map.fitBounds(L.latLngBounds(coords).pad(0.2))
    }, [points, disabled])
    return null
}

function Carousel({ images = [] }) {
    const ref = useRef(null)
    const [index, setIndex] = useState(0)

    const scrollToIndex = (i) => {
        const el = ref.current
        if (!el) return
        const clamped = Math.max(0, Math.min(i, images.length - 1))
        el.scrollTo({ left: clamped * el.clientWidth, behavior: 'smooth' })
        setIndex(clamped)
    }

    useEffect(() => {
        const el = ref.current
        if (!el) return
        const onScroll = () => {
            const i = Math.round(el.scrollLeft / el.clientWidth)
            if (i !== index) setIndex(i)
        }
        el.addEventListener('scroll', onScroll, { passive: true })
        return () => el.removeEventListener('scroll', onScroll)
    }, [index])

    if (!images.length) return <div className="aspect-video bg-gray-100" />

    return (
        <div className="relative group">
            <div
                ref={ref}
                className="flex overflow-x-auto no-scrollbar snap-x snap-mandatory scroll-smooth"
                tabIndex={0}
                onKeyDown={(e) => {
                    if (e.key === 'ArrowLeft') scrollToIndex(index - 1)
                    if (e.key === 'ArrowRight') scrollToIndex(index + 1)
                }}
            >
                {images.map((src, i) => (
                    <img
                        key={i}
                        src={src}
                        loading="lazy"
                        alt=""
                        className="snap-center shrink-0 w-full aspect-video object-cover"
                    />
                ))}
            </div>

            {images.length > 1 && (
                <>
                    <button
                        type="button"
                        aria-label="Image précédente"
                        title="Image précédente"
                        onClick={() => scrollToIndex(index - 1)}
                        className="absolute left-2 top-1/2 -translate-y-1/2 w-9 h-9 grid place-items-center rounded-full bg-white/80 backdrop-blur hover:bg-white shadow opacity-0 group-hover:opacity-100 transition"
                    >
                        ‹
                    </button>
                    <button
                        type="button"
                        aria-label="Image suivante"
                        title="Image suivante"
                        onClick={() => scrollToIndex(index + 1)}
                        className="absolute right-2 top-1/2 -translate-y-1/2 w-9 h-9 grid place-items-center rounded-full bg-white/80 backdrop-blur hover:bg-white shadow opacity-0 group-hover:opacity-100 transition"
                    >
                        ›
                    </button>

                    <div className="absolute bottom-2 left-1/2 -translate-x-1/2 flex gap-1 px-2 py-1 rounded-full bg-black/40">
                        {images.map((_, i) => (
                            <button
                                key={i}
                                type="button"
                                onClick={() => scrollToIndex(i)}
                                aria-label={`Aller à l'image ${i + 1}`}
                                className={`h-1.5 w-1.5 rounded-full ${i === index ? 'bg-white' : 'bg-white/50'}`}
                            />
                        ))}
                    </div>
                </>
            )}
        </div>
    )
}

function ListingCard({ item }) {
    const { id, title, url, price_amount, price_currency, rating, reviews_count, guests, bedrooms, beds, bathrooms, city, region, images = [], amenities = [] } = item
    return (
        <div className="flex flex-col border rounded-xl overflow-hidden hover:shadow transition bg-white" id={`listing-${id}`}>
            <Carousel images={images.length ? images : (item.image_url ? [item.image_url] : [])} />
            <div className="p-3 space-y-2">
                <div className="font-medium line-clamp-1">{title}</div>
                <div className="text-sm text-gray-600 line-clamp-1">{[city, region].filter(Boolean).join(' · ')}</div>
                <div className="text-sm">{guests ?? '—'} voyageurs · {bedrooms ?? '—'} ch · {beds ?? '—'} lits · {bathrooms ?? '—'} sdb</div>
                <div className="flex flex-wrap gap-1">
                    {amenities.slice(0,6).map((a, i) => (
                        <span key={i} className="text-xs bg-gray-100 px-2 py-1 rounded-full">{a}</span>
                    ))}
                </div>
                <div className="flex justify-between items-center pt-1">
                    <div className="font-semibold">{price_amount != null ? `${price_amount} ${price_currency || 'EUR'}` : '—'}</div>
                    <div className="text-sm text-gray-600">{rating != null ? `★ ${Number(rating).toFixed(2)} (${reviews_count ?? 0})` : '—'}</div>
                </div>
                {url && (
                    <div className="pt-2">
                        <a
                            href={url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
                        >
                            Voir sur Airbnb <span aria-hidden>↗︎</span>
                        </a>
                    </div>
                )}
            </div>
        </div>
    )
}

function GridView({ items }) {
    return <div className="p-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">{items.map(item => <ListingCard key={item.id} item={item} />)}</div>
}

function ListView({ items }) {
    return (
        <div className="divide-y">
            {items.map(item => (
                <div key={item.id} className="p-3">
                    <div className="grid grid-cols-12 gap-3">
                        <div className="col-span-12 sm:col-span-4 md:col-span-3 rounded-lg overflow-hidden">
                            <Carousel images={item.images?.length ? item.images : (item.image_url ? [item.image_url] : [])} />
                        </div>
                        <div className="col-span-12 sm:col-span-8 md:col-span-9 flex flex-col gap-2">
                            <div className="text-lg font-semibold hover:underline">{item.title}</div>
                            <div className="text-gray-600">{[item.city, item.region].filter(Boolean).join(' · ')}</div>
                            <div className="text-sm">{item.guests ?? '—'} voyageurs · {item.bedrooms ?? '—'} ch · {item.beds ?? '—'} lits · {item.bathrooms ?? '—'} sdb</div>
                            <div className="flex flex-wrap gap-1">
                                {item.amenities?.slice(0,8).map((a, i) => <span key={i} className="text-xs bg-gray-100 px-2 py-1 rounded-full">{a}</span>)}
                            </div>
                            <div className="flex items-center gap-4 mt-auto">
                                <div className="font-semibold">{item.price_amount != null ? `${item.price_amount} ${item.price_currency || 'EUR'}` : '—'}</div>
                                <div className="text-sm text-gray-600">{item.rating != null ? `★ ${Number(item.rating).toFixed(2)} (${item.reviews_count ?? 0})` : '—'}</div>
                            </div>
                            {item.url && (
                                <div className="mt-2">
                                    <a
                                        href={item.url}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="inline-flex items-center gap-1 text-sm text-blue-600 hover:underline"
                                    >
                                        Voir sur Airbnb <span aria-hidden>↗︎</span>
                                    </a>
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            ))}
        </div>
    )
}

function MapView({ points, onSelect }) {
    const items = points.filter(p => p.lat != null && p.lng != null)
    return (
        <div className="h-[calc(100vh-56px)]">
            <MapContainer 
                center={[46.5, 2.5]} 
                zoom={6} 
                scrollWheelZoom={false}
                gestureHandling={true}
                className="h-full w-full"
            >
                <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap"/>
                <FitBounds points={items} />
                {items.map(p => (
                    <Marker
                        key={p.id}
                        position={[p.lat, p.lng]}
                        icon={markerIcon}
                        eventHandlers={{ click: () => onSelect && onSelect(p.id) }}
                    >
                        <Popup>
                            <div className="w-56">
                                {p.image_url && <img src={p.image_url} className="w-full h-28 object-cover rounded" loading="lazy" alt="" />}
                                <div className="font-medium mt-1">{p.title}</div>
                                <div className="text-sm">{p.price_amount != null ? `${p.price_amount} €` : ''}</div>
                                <a
  className="inline-flex items-center gap-1 mt-2 text-sm text-blue-600 hover:underline"
  href={p.url} target="_blank" rel="noreferrer"
>
  Voir sur Airbnb <span aria-hidden>↗︎</span>
</a>
                            </div>
                        </Popup>
                    </Marker>
                ))}
            </MapContainer>
        </div>
    )
}

function Filters({ filters, setFilters, apply }) {
    const amenities = useAmenities()
    const [amSelected, setAmSelected] = useState([])
    useEffect(() => { setAmSelected(filters.amenities || []) }, [filters.amenities])

    const toggleAmenity = (name) => {
        setAmSelected(prev => prev.includes(name) ? prev.filter(x => x !== name) : [...prev, name])
    }

    return (
        <div className="p-3 bg-white border-b space-y-2">
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
                <input className="px-3 py-2 border rounded-lg" placeholder="Ville" value={filters.city||''} onChange={e=>setFilters(f=>({...f, city:e.target.value}))} />
                <input className="px-3 py-2 border rounded-lg" placeholder="Région" value={filters.region||''} onChange={e=>setFilters(f=>({...f, region:e.target.value}))} />
                <input className="px-3 py-2 border rounded-lg" placeholder="Pays" value={filters.country||''} onChange={e=>setFilters(f=>({...f, country:e.target.value}))} />
                <input className="px-3 py-2 border rounded-lg" placeholder="Recherche (titre, ville, région)" value={filters.q||''} onChange={e=>setFilters(f=>({...f, q:e.target.value}))} />
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-6 gap-2">
                <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Prix min" value={filters.price_min||''} onChange={e=>setFilters(f=>({...f, price_min:e.target.value}))} />
                <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Prix max" value={filters.price_max||''} onChange={e=>setFilters(f=>({...f, price_max:e.target.value}))} />
                <input type="number" step="0.01" className="px-3 py-2 border rounded-lg" placeholder="Note min" value={filters.rating_min||''} onChange={e=>setFilters(f=>({...f, rating_min:e.target.value}))} />
                <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Avis min" value={filters.reviews_min||''} onChange={e=>setFilters(f=>({...f, reviews_min:e.target.value}))} />
                <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Chambres min" value={filters.bedrooms_min||''} onChange={e=>setFilters(f=>({...f, bedrooms_min:e.target.value}))} />
                <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Lits min" value={filters.beds_min||''} onChange={e=>setFilters(f=>({...f, beds_min:e.target.value}))} />
                <input type="number" step="0.5" className="px-3 py-2 border rounded-lg" placeholder="Sdb min" value={filters.bathrooms_min||''} onChange={e=>setFilters(f=>({...f, bathrooms_min:e.target.value}))} />
                <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Voyageurs min" value={filters.guests_min||''} onChange={e=>setFilters(f=>({...f, guests_min:e.target.value}))} />
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={!!filters.superhost} onChange={e=>setFilters(f=>({...f, superhost:e.target.checked}))}/><span>Superhôte</span></label>
                <label className="inline-flex items-center gap-2"><input type="checkbox" checked={!!filters.guest_favorite} onChange={e=>setFilters(f=>({...f, guest_favorite:e.target.checked}))}/><span>Coup de cœur</span></label>
            </div>

            <div className="space-y-2">
                <div className="flex items-center justify-between">
                    <div className="font-medium">Amenities</div>
                    <div className="flex items-center gap-3 text-sm">
                        <label className="inline-flex items-center gap-2"><input type="radio" name="amode" checked={(filters.amenities_mode||'any')==='any'} onChange={()=>setFilters(f=>({...f, amenities_mode:'any'}))}/> <span>Au moins un</span></label>
                        <label className="inline-flex items-center gap-2"><input type="radio" name="amode" checked={(filters.amenities_mode||'any')==='all'} onChange={()=>setFilters(f=>({...f, amenities_mode:'all'}))}/> <span>Tous</span></label>
                    </div>
                </div>
                <div className="flex flex-wrap gap-2 max-h-40 overflow-auto p-1 border rounded-lg">
                    {amenities.map(a => (
                        <button key={a.id} type="button" onClick={()=>toggleAmenity(a.name)} className={`text-sm px-2 py-1 rounded-full border ${amSelected.includes(a.name) ? 'bg-black text-white border-black' : 'bg-white hover:bg-gray-50'}`}>
                            {a.name}
                        </button>
                    ))}
                </div>
            </div>

            <div className="flex items-center justify-between gap-2 pt-2">
                <button onClick={()=>{ setFilters(f=>({...f, amenities: amSelected})); apply(); }} className="px-3 py-2 rounded-lg bg-black text-white">Appliquer</button>
                <button onClick={()=>{ setFilters({}); setFilters(f=>({...f, amenities: []})); apply(); }} className="px-3 py-2 rounded-lg border">Réinitialiser</button>
            </div>
        </div>
    )
}

function SortBar({ sortField, setSortField, sortDir, setSortDir }) {
    return (
        <div className="flex items-center gap-2 p-3 bg-white border-b">
            <div className="font-medium">Trier par</div>
            <select value={sortField} onChange={e=>setSortField(e.target.value)} className="px-3 py-2 border rounded-lg">
                {SORT_FIELDS.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}
            </select>
            <button onClick={()=>setSortDir(d=>d==='asc'?'desc':'asc')} className="px-3 py-2 border rounded-lg">
                {sortDir==='asc' ? '↑' : '↓'}
            </button>
        </div>
    )
}

function Pagination({ page, perPage, total, onChange }) {
    const totalPages = Math.max(1, Math.ceil(total / perPage))
    const go = (p) => onChange(Math.min(totalPages, Math.max(1, p)))
    const pages = []
    for (let i=Math.max(1, page-2); i<=Math.min(totalPages, page+2); i++) pages.push(i)
    return (
        <div className="flex items-center justify-center gap-2 p-3">
            <button className="px-3 py-2 border rounded" onClick={()=>go(page-1)} disabled={page<=1}>Précédent</button>
            {pages.map(p => (
                <button key={p} className={`px-3 py-2 border rounded ${p===page?'bg-black text-white':''}`} onClick={()=>go(p)}>{p}</button>
            ))}
            <button className="px-3 py-2 border rounded" onClick={()=>go(page+1)} disabled={page>=totalPages}>Suivant</button>
            <div className="text-sm text-gray-600 ml-2">{total} résultats</div>
        </div>
    )
}

export default function App() {
    const [view, setView] = useState('grid')
    const [filters, setFilters] = useState({ amenities: [], amenities_mode: 'any' })
    const [sortField, setSortField] = useState('price_amount')
    const [sortDir, setSortDir] = useState('asc')
    const [page, setPage] = useState(1)
    const [perPage, setPerPage] = useState(24)
    const [mapKeepFocus, setMapKeepFocus] = useState(false) // État pour préserver le focus de la carte

    const listRef = useRef(null)
    
    const handleFindAndNavigateToListing = async (listingId) => {
        try {
            // Récupérer tous les résultats par petits lots
            const searchParams = { ...params }
            delete searchParams.page
            delete searchParams.per_page
            
            let allItems = []
            let currentPage = 1
            const batchSize = 100 // Taille de lot acceptable
            
            // Faire plusieurs appels pour récupérer tous les résultats
            while (true) {
                const batchParams = { ...searchParams, page: currentPage, per_page: batchSize }
                const response = await axios.get(`${API}/api/listings`, { 
                    params: batchParams,
                    timeout: 10000
                })
                
                const batchItems = response.data.items || []
                const total = response.data.total || 0
                
                allItems = allItems.concat(batchItems)
                
                // Si on a moins que la taille de lot ou qu'on a tout récupéré, on s'arrête
                if (batchItems.length < batchSize || allItems.length >= total) {
                    break
                }
                
                currentPage++
            }
            
            // Trouver l'index du logement
            const itemIndex = allItems.findIndex(item => item.id === listingId)
            
            if (itemIndex !== -1) {
                // Calculer la page où se trouve le logement
                const targetPage = Math.floor(itemIndex / perPage) + 1
                
                if (targetPage !== page) {
                    // Changer de page
                    setPage(targetPage)
                    
                    // Attendre que la nouvelle page soit chargée, puis scroller
                    setTimeout(() => {
                        const container = document.querySelector('.overflow-auto.p-3.space-y-3') ||
                                         document.querySelector('[class*="overflow-auto"]') ||
                                         listRef.current
                        const newEl = document.getElementById(`listing-${listingId}`)

                        if (newEl && container) {
                            const containerRect = container.getBoundingClientRect()
                            const elRect = newEl.getBoundingClientRect()
                            const currentScrollTop = container.scrollTop
                            const targetScrollTop = currentScrollTop + (elRect.top - containerRect.top) - 20
                            
                            container.scrollTo({ top: Math.max(0, targetScrollTop), behavior: 'smooth' })
                            
                            // Effet visuel
                            newEl.classList.add('ring-2', 'ring-blue-500', 'rounded-xl')
                            setTimeout(() => newEl.classList.remove('ring-2', 'ring-blue-500'), 2000)
                        }
                    }, 500) // Délai pour laisser le temps au composant de se recharger
                }
            } else {
                // Logement non trouvé (ne devrait pas arriver si les filtres sont cohérents)
                console.warn('❌ Logement non trouvé dans les résultats filtrés:', listingId)
            }
        } catch (error) {
            console.error('❌ Erreur lors de la recherche du logement:', error)
        }
    }

    const handleSelectOnMap = (listingId) => {

        const container = document.querySelector('.overflow-auto.p-3.space-y-3') || 
                         document.querySelector('[class*="overflow-auto"]') ||
                         listRef.current
        const el = document.getElementById(`listing-${listingId}`)
        
        if (container && el) {
            // L'élément est dans la liste actuelle - scroll vers lui
            const containerRect = container.getBoundingClientRect()
            const elRect = el.getBoundingClientRect()
            const currentScrollTop = container.scrollTop
            const targetScrollTop = currentScrollTop + (elRect.top - containerRect.top) - 20
            
            container.scrollTo({ top: Math.max(0, targetScrollTop), behavior: 'smooth' })
            
            // Effet visuel temporaire
            el.classList.add('ring-2', 'ring-blue-500', 'rounded-xl')
            setTimeout(() => el.classList.remove('ring-2', 'ring-blue-500'), 2000)
        } else if (!el) {
            // L'élément n'est pas dans la liste actuelle - chercher la bonne page
            handleFindAndNavigateToListing(listingId)
        } else {
            console.log('❌ Container non trouvé')
        }
    }


    const applied = useMemo(() => ({ ...filters }), [filters])

    const params = useMemo(() => {
        const p = { sort_field: sortField, sort_dir: sortDir, page, per_page: perPage, images_preview: 5 }
        for (const [k,v] of Object.entries(applied)) {
            if (v === '' || v == null) continue
            if (k === 'amenities' && Array.isArray(v) && v.length) p[k] = v.join(',')
            else p[k] = v
        }
        return p
    }, [applied, sortField, sortDir, page, perPage])

    const { items, total, loading } = useListings(params)
    const geo = useGeo(applied)

    const applyFilters = () => { setPage(1) }

    return (
        <div className="min-h-screen">
            <div className="flex items-center gap-2 p-3 bg-white border-b sticky top-0 z-10">
                <div className="inline-flex rounded-lg shadow-sm overflow-hidden">
                    {['list','grid','map'].map(id => (
                        <button key={id} onClick={()=>setView(id)} className={`px-3 py-2 text-sm font-medium border ${view===id ? 'bg-black text-white' : 'bg-white hover:bg-gray-100'}`}>{id==='list'?'Liste':id==='grid'?'Grille':'Carte'}</button>
                    ))}
                </div>
                <div className="ml-auto flex items-center gap-2">
                    <select value={perPage} onChange={e=>{ setPerPage(Number(e.target.value)); setPage(1) }} className="px-3 py-2 border rounded-lg">
                        {[12,24,48,60,96].map(n => <option key={n} value={n}>{n}/page</option>)}
                    </select>
                </div>
            </div>

            <Filters filters={filters} setFilters={setFilters} apply={applyFilters} />
            <SortBar sortField={sortField} setSortField={setSortField} sortDir={sortDir} setSortDir={setSortDir} />

            {loading && <div className="p-3 text-sm text-gray-500">Chargement…</div>}

            {!loading && view === 'list' && <ListView items={items} />}
            {!loading && view === 'grid' && <GridView items={items} />}
            {!loading && view === 'map' && (
                <div className="grid grid-cols-12">
                    <div className="col-span-12 lg:col-span-7 order-2 lg:order-1"><MapView points={geo} onSelect={handleSelectOnMap} /></div>
                    <div className="col-span-12 lg:col-span-5 order-1 lg:order-2 max-h-[calc(100vh-56px)] overflow-auto p-3 space-y-3">
                        {items.map(item => <ListingCard key={item.id} item={item} />)}
                    </div>
                </div>
            )}

            {!loading && <Pagination page={page} perPage={perPage} total={total} onChange={setPage} />}
        </div>
    )
}