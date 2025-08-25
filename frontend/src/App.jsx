import React, { useEffect, useMemo, useState } from 'react'
import axios from 'axios'
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet'
import L from 'leaflet'

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const tabs = [
    { id: 'list', label: 'Liste' },
    { id: 'grid', label: 'Grille' },
    { id: 'map', label: 'Carte' },
]

const sortOptions = [
    { id: 'price_asc', label: 'Prix ↑' },
    { id: 'price_desc', label: 'Prix ↓' },
    { id: 'rating_desc', label: 'Note ↓' },
    { id: 'reviews_desc', label: 'Avis ↓' },
    { id: 'beds_desc', label: 'Lits ↓' },
    { id: 'bedrooms_desc', label: 'Chambres ↓' },
    { id: 'guests_desc', label: 'Voyageurs ↓' },
    { id: 'title_asc', label: 'Titre A→Z' },
]

const markerIcon = new L.Icon({
    iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
    shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
    iconSize: [25, 41],
    iconAnchor: [12, 41],
    popupAnchor: [1, -34],
    shadowSize: [41, 41]
})

function useListings(params) {
    const [data, setData] = useState({ total: 0, items: [], loading: true })
    useEffect(() => {
        let cancelled = false
        setData(d => ({ ...d, loading: true }))
        axios.get(`${API}/api/listings`, { params })
            .then(r => { if (!cancelled) setData({ total: r.data.total, items: r.data.items, loading: false }) })
            .catch(() => { if (!cancelled) setData({ total: 0, items: [], loading: false }) })
        return () => { cancelled = true }
    }, [JSON.stringify(params)])
    return data
}

function useGeo(region) {
    const [items, setItems] = useState([])
    useEffect(() => {
        axios.get(`${API}/api/geo`, { params: { region }})
            .then(r => setItems(r.data.items || []))
            .catch(() => setItems([]))
    }, [region])
    return items
}

function Toolbar({ view, setView, q, setQ, sort, setSort }) {
    return (
        <div className="flex flex-wrap items-center gap-2 p-3 bg-white border-b sticky top-0 z-10">
            <div className="inline-flex rounded-lg shadow-sm overflow-hidden">
                {tabs.map(t => (
                    <button key={t.id}
                            onClick={() => setView(t.id)}
                            className={`px-3 py-2 text-sm font-medium border ${view===t.id ? 'bg-black text-white' : 'bg-white hover:bg-gray-100'}`}>{t.label}</button>
                ))}
            </div>
            <input
                value={q}
                onChange={e => setQ(e.target.value)}
                placeholder="Rechercher (titre, ville, région)"
                className="flex-1 min-w-[200px] px-3 py-2 border rounded-lg focus:outline-none focus:ring"
            />
            <select value={sort} onChange={e => setSort(e.target.value)} className="px-3 py-2 border rounded-lg">
                {sortOptions.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}
            </select>
        </div>
    )
}

function ListingCard({ item }) {
    const {
        id, title, url, image_url, price_amount, price_currency,
        rating, reviews_count, guests, bedrooms, beds, bathrooms,
        city, region
    } = item
    return (
        <a href={url} target="_blank" rel="noreferrer"
           className="flex flex-col border rounded-xl overflow-hidden hover:shadow transition bg-white">
            <div className="aspect-video bg-gray-100 overflow-hidden">
                {image_url ? <img src={image_url} alt={title} className="w-full h-full object-cover"/> : <div className="w-full h-full grid place-items-center text-gray-400">(pas d'image)</div>}
            </div>
            <div className="p-3 space-y-1">
                <div className="font-medium line-clamp-1">{title}</div>
                <div className="text-sm text-gray-600 line-clamp-1">{[city, region].filter(Boolean).join(' · ')}</div>
                <div className="text-sm">{guests ?? '—'} voyageurs · {bedrooms ?? '—'} ch · {beds ?? '—'} lits · {bathrooms ?? '—'} sdb</div>
                <div className="flex justify-between items-center pt-1">
                    <div className="font-semibold">{price_amount != null ? `${price_amount} ${price_currency || 'EUR'}` : '—'}</div>
                    <div className="text-sm text-gray-600">{rating != null ? `★ ${rating.toFixed(2)} (${reviews_count ?? 0})` : '—'}</div>
                </div>
            </div>
        </a>
    )
}

function ListView({ items }) {
    return (
        <div className="divide-y">
            {items.map(item => (
                <div key={item.id} className="p-3">
                    <div className="grid grid-cols-12 gap-3">
                        <a className="col-span-12 sm:col-span-4 md:col-span-3 aspect-video overflow-hidden rounded-lg" href={item.url} target="_blank" rel="noreferrer">
                            {item.image_url ? <img src={item.image_url} className="w-full h-full object-cover"/> : <div className="w-full h-full bg-gray-100"/>}
                        </a>
                        <div className="col-span-12 sm:col-span-8 md:col-span-9 flex flex-col gap-1">
                            <a href={item.url} target="_blank" rel="noreferrer" className="text-lg font-semibold hover:underline">{item.title}</a>
                            <div className="text-gray-600">{[item.city, item.region].filter(Boolean).join(' · ')}</div>
                            <div className="text-sm">{item.guests ?? '—'} voyageurs · {item.bedrooms ?? '—'} ch · {item.beds ?? '—'} lits · {item.bathrooms ?? '—'} sdb</div>
                            <div className="flex items-center gap-4 mt-auto">
                                <div className="font-semibold">{item.price_amount != null ? `${item.price_amount} ${item.price_currency || 'EUR'}` : '—'}</div>
                                <div className="text-sm text-gray-600">{item.rating != null ? `★ ${item.rating.toFixed(2)} (${item.reviews_count ?? 0})` : '—'}</div>
                            </div>
                        </div>
                    </div>
                </div>
            ))}
        </div>
    )
}

function GridView({ items }) {
    return (
        <div className="p-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {items.map(item => <ListingCard key={item.id} item={item} />)}
        </div>
    )
}

function FitBounds({ points }) {
    const map = useMap()
    useEffect(() => {
        const coords = points.filter(p => p.lat != null && p.lng != null).map(p => [p.lat, p.lng])
        if (coords.length === 0) return
        const bounds = L.latLngBounds(coords)
        map.fitBounds(bounds.pad(0.2))
    }, [points])
    return null
}

function MapView({ points, onFocusId }) {
    const items = points.filter(p => p.lat != null && p.lng != null)
    return (
        <div className="h-[calc(100vh-56px)]">
            <MapContainer center={[46.5, 2.5]} zoom={6} scrollWheelZoom className="h-full w-full">
                <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap"/>
                <FitBounds points={items} />
                {items.map(p => (
                    <Marker key={p.id} position={[p.lat, p.lng]} icon={markerIcon} eventHandlers={{ click: () => onFocusId(p.id) }}>
                        <Popup>
                            <div className="w-56">
                                {p.image_url && <img src={p.image_url} className="w-full h-28 object-cover rounded"/>}
                                <a className="font-medium hover:underline block mt-1" href={p.url} target="_blank" rel="noreferrer">{p.title}</a>
                                <div className="text-sm">{p.price_amount != null ? `${p.price_amount} €` : ''}</div>
                            </div>
                        </Popup>
                    </Marker>
                ))}
            </MapContainer>
        </div>
    )
}

export default function App() {
    const [view, setView] = useState('grid')
    const [q, setQ] = useState('')
    const [sort, setSort] = useState('price_asc')
    const [focusedId, setFocusedId] = useState(null)

    const params = useMemo(() => ({ q: q || undefined, sort, limit: 60, offset: 0 }), [q, sort])
    const { items, total, loading } = useListings(params)
    const geo = useGeo(undefined)

    useEffect(() => { if (focusedId) {
        const el = document.getElementById(`card-${focusedId}`)
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }}, [focusedId])

    return (
        <div className="min-h-screen">
            <Toolbar view={view} setView={setView} q={q} setQ={setQ} sort={sort} setSort={setSort} />

            {loading && <div className="p-3 text-sm text-gray-500">Chargement…</div>}

            {!loading && view === 'list' && (
                <ListView items={items} />
            )}

            {!loading && view === 'grid' && (
                <div className="p-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                    {items.map(item => (
                        <div id={`card-${item.id}`} key={item.id}><ListingCard item={item} /></div>
                    ))}
                </div>
            )}

            {!loading && view === 'map' && (
                <div className="grid grid-cols-12">
                    <div className="col-span-12 lg:col-span-7 order-2 lg:order-1">
                        <MapView points={geo} onFocusId={setFocusedId} />
                    </div>
                    <div className="col-span-12 lg:col-span-5 order-1 lg:order-2 max-h-[calc(100vh-56px)] overflow-auto p-3 space-y-3">
                        {items.map(item => (
                            <div id={`card-${item.id}`} key={item.id} className={focusedId===item.id? 'ring-2 ring-black rounded-xl' : ''}>
                                <ListingCard item={item} />
                            </div>
                        ))}
                    </div>
                </div>
            )}
        </div>
    )
}