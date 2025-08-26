import React, { useEffect, useMemo, useRef, useState } from 'react'
import axios from 'axios'
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet'
import L from 'leaflet'
import 'leaflet-gesture-handling'
import 'leaflet-gesture-handling/dist/leaflet-gesture-handling.css'

const API = import.meta.env.VITE_API_URL || ''

// Fix pour les icônes par défaut de Leaflet
delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
    iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
    iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
    shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
})

const markerIcon = new L.Icon({
    iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
    shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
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

function useLocationOptions() {
    const [options, setOptions] = useState({ cities: [], departments: [], regions: [], countries: [] })
    useEffect(() => { 
        axios.get(`${API}/api/locations/options`)
            .then(r => setOptions(r.data))
            .catch(() => setOptions({ cities: [], departments: [], regions: [], countries: [] }))
    }, [])
    return options
}

function useListings(params, isMapView = false) {
    const [data, setData] = useState({ total: 0, items: [], loading: true, page: 1, per_page: params.per_page || 24 })
    const prevParamsRef = useRef(null)
    
    useEffect(() => {
        let cancelled = false
        const currentParams = JSON.stringify(params)
        const prevParams = prevParamsRef.current
        
        // En vue carte, ne pas afficher loading si seule la page change
        const isPageOnlyChange = isMapView && prevParams && (() => {
            const prev = JSON.parse(prevParams)
            const curr = JSON.parse(currentParams)
            return Object.keys(curr).every(key => {
                if (key === 'page') return true // Ignore page changes
                return prev[key] === curr[key]
            })
        })()
        
        if (!isPageOnlyChange) {
            setData(d => ({ ...d, loading: true }))
        }
        
        axios.get(`${API}/api/listings`, { params })
            .then(r => { 
                if (!cancelled) setData({ 
                    total: r.data.total, 
                    items: r.data.items, 
                    loading: false, 
                    page: r.data.page, 
                    per_page: r.data.per_page 
                }) 
            })
            .catch(() => { 
                if (!cancelled) setData({ 
                    total: 0, 
                    items: [], 
                    loading: false, 
                    page: 1, 
                    per_page: params.per_page || 24 
                }) 
            })
        
        prevParamsRef.current = currentParams
        return () => { cancelled = true }
    }, [JSON.stringify(params), isMapView])
    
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
    const { id, title, url, price_amount, price_currency, rating, reviews_count, guests, bedrooms, beds, bathrooms, city, department, region, images = [], amenities = [] } = item
    return (
        <div className="flex flex-col border rounded-xl overflow-hidden hover:shadow transition bg-white" id={`listing-${id}`}>
            <Carousel images={images.length ? images : (item.image_url ? [item.image_url] : [])} />
            <div className="p-3 space-y-2">
                <div className="font-medium line-clamp-1">{title}</div>
                <div className="text-sm text-gray-600 line-clamp-1">{[city, department, region].filter(Boolean).join(' · ')}</div>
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
                            <div className="text-gray-600">{[item.city, item.department, item.region].filter(Boolean).join(' · ')}</div>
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
    
    console.log(`MapView: ${points.length} points total, ${items.length} avec coordonnées GPS`)
    
    return (
        <div className="h-96 lg:h-[650px]">
            <MapContainer 
                center={[46.5, 2.5]} 
                zoom={6} 
                scrollWheelZoom={false}
                gestureHandling={'mobile'}
                className="h-full w-full rounded-lg border"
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

// Groupement intelligent des amenities
function groupAmenities(amenities) {
    const groups = {}
    const ungrouped = []
    
    amenities.forEach(amenity => {
        const name = amenity.name
        let grouped = false
        
        // Patterns de regroupement
        const patterns = [
            { prefix: 'Vue', group: '🏞️ Vues' },
            { prefix: 'TV', group: '📺 Télévision' },
            { prefix: 'Télévision', group: '📺 Télévision' },
            { prefix: 'Piscine', group: '🏊‍♀️ Piscines' },
            { prefix: 'Wifi', group: '📶 Internet' },
            { prefix: 'Vitesse', group: '📶 Internet' },
            { prefix: 'Connexion', group: '📶 Internet' },
            { prefix: 'Lave-linge', group: '🧺 Lessive' },
            { prefix: 'Sèche-linge', group: '🧺 Lessive' },
            { prefix: 'Sèche-cheveux', group: '🧼 Salle de bain' },
            { prefix: 'Baignoire', group: '🧼 Salle de bain' },
            { prefix: 'Parking', group: '🚗 Stationnement' },
            { prefix: 'Garage', group: '🚗 Stationnement' },
            { prefix: 'Stationnement', group: '🚗 Stationnement' },
            { prefix: 'Allée de stationnement', group: '🚗 Stationnement' },
            { prefix: 'Abri voiture', group: '🚗 Stationnement' },
            { prefix: 'Jacuzzi', group: '🛁 Spa & Bien-être' },
            { prefix: 'Sauna', group: '🛁 Spa & Bien-être' },
            { prefix: 'Salle de sport', group: '🛁 Spa & Bien-être' },
            { prefix: 'Cheminée', group: '🔥 Chauffage' },
            { prefix: 'Climatisation', group: '❄️ Refroidissement' },
            { prefix: 'Climatiseur', group: '❄️ Refroidissement' },
            { prefix: 'Cuisine', group: '🍳 Cuisine' },
            { prefix: 'Four', group: '🍳 Cuisine' },
            { prefix: 'Réfrigérateur', group: '🍳 Cuisine' },
            { prefix: 'Lit parapluie', group: '👶 Enfants' },
            { prefix: 'Lit pour bébé', group: '👶 Enfants' },
            { prefix: 'Chaise haute', group: '👶 Enfants' },
            { prefix: 'Livres et jouets', group: '👶 Enfants' },
            { prefix: 'Patio', group: '🌿 Extérieur' },
            { prefix: 'Privé : patio', group: '🌿 Extérieur' },
            { prefix: 'Arrière-cour', group: '🌿 Extérieur' },
            { prefix: 'Front de mer', group: '🌿 Extérieur' },
            { prefix: 'Accès', group: '🌿 Extérieur' },
            { prefix: 'Brasero', group: '🌿 Extérieur' }
        ]
        
        for (const pattern of patterns) {
            if (name.startsWith(pattern.prefix)) {
                if (!groups[pattern.group]) groups[pattern.group] = []
                groups[pattern.group].push(amenity)
                grouped = true
                break
            }
        }
        
        if (!grouped) {
            ungrouped.push(amenity)
        }
    })
    
    // Ajouter les non-groupés dans "Autres"
    if (ungrouped.length > 0) {
        groups['🏠 Autres'] = ungrouped
    }
    
    return groups
}

function MultiSelect({ options, values, onChange, placeholder, className }) {
    const [isOpen, setIsOpen] = useState(false)
    const ref = useRef(null)
    
    useEffect(() => {
        const handleClickOutside = (event) => {
            if (ref.current && !ref.current.contains(event.target)) {
                setIsOpen(false)
            }
        }
        document.addEventListener('mousedown', handleClickOutside)
        return () => document.removeEventListener('mousedown', handleClickOutside)
    }, [])
    
    const toggleValue = (value) => {
        if (values.includes(value)) {
            onChange(values.filter(v => v !== value))
        } else {
            onChange([...values, value])
        }
    }
    
    const displayText = values.length === 0 ? placeholder : `${values.length} sélectionné(s)`
    
    return (
        <div ref={ref} className={`relative ${className}`}>
            <button
                type="button"
                onClick={() => setIsOpen(!isOpen)}
                className="w-full px-3 py-2 border rounded-lg text-left bg-white flex justify-between items-center"
            >
                <span className={values.length === 0 ? 'text-gray-400' : ''}>{displayText}</span>
                <span>{isOpen ? '▲' : '▼'}</span>
            </button>
            
            {isOpen && (
                <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-auto">
                    {options.map(option => (
                        <label key={option.value} className="flex items-center p-2 hover:bg-gray-50 cursor-pointer">
                            <input
                                type="checkbox"
                                checked={values.includes(option.value)}
                                onChange={() => toggleValue(option.value)}
                                className="mr-2"
                            />
                            <span className="flex-1">{option.value}</span>
                            <span className="text-xs text-gray-500">({option.count})</span>
                        </label>
                    ))}
                </div>
            )}
        </div>
    )
}

function Filters({ filters, setFilters, apply }) {
    const amenities = useAmenities()
    const locationOptions = useLocationOptions()
    const [amSelected, setAmSelected] = useState([])
    const [expandedGroups, setExpandedGroups] = useState({})
    const [amenitiesExpanded, setAmenitiesExpanded] = useState(false)
    
    useEffect(() => { 
        setAmSelected(filters.amenities || [])
        // Auto-expand groups that have selected items
        const grouped = groupAmenities(amenities)
        const newExpanded = {}
        Object.entries(grouped).forEach(([groupName, groupAmenities]) => {
            const hasSelected = groupAmenities.some(a => (filters.amenities || []).includes(a.name))
            if (hasSelected) newExpanded[groupName] = true
        })
        setExpandedGroups(newExpanded)
    }, [filters.amenities, amenities])

    const toggleAmenity = (name) => {
        setAmSelected(prev => prev.includes(name) ? prev.filter(x => x !== name) : [...prev, name])
    }
    
    const toggleGroup = (groupName) => {
        setExpandedGroups(prev => ({ ...prev, [groupName]: !prev[groupName] }))
    }

    const groupedAmenities = groupAmenities(amenities)

    // Options pour les selects
    const ratingOptions = [1, 2, 3, 4, 5].map(r => ({ value: r, label: `${r} étoile${r > 1 ? 's' : ''}` }))
    const reviewsOptions = [
        { value: 0, label: 'Aucun minimum' },
        { value: 10, label: '10+ avis' },
        { value: 20, label: '20+ avis' },
        { value: 30, label: '30+ avis' },
        { value: 50, label: '50+ avis' },
        { value: 100, label: '100+ avis' },
        { value: 200, label: '200+ avis' },
        { value: 500, label: '500+ avis' }
    ]
    const bedroomsOptions = [1, 2, 3, 4, 5, 6].map(r => ({ value: r, label: `${r}${r === 6 ? '+' : ''} chambre${r > 1 ? 's' : ''}` }))
    const bedsOptions = [1, 2, 3, 4, 5, 6].map(r => ({ value: r, label: `${r}${r === 6 ? '+' : ''} lit${r > 1 ? 's' : ''}` }))
    const bathroomsOptions = [1, 1.5, 2, 2.5, 3, 4].map(r => ({ value: r, label: `${r}${r === 4 ? '+' : ''} sdb` }))
    const guestsOptions = [1, 2, 3, 4, 5, 6, 8, 10, 12].map(r => ({ value: r, label: `${r}${r === 12 ? '+' : ''} voyageur${r > 1 ? 's' : ''}` }))

    return (
        <div className="p-3 bg-white border-b space-y-4">
            {/* Filtres géographiques */}
            <div className="space-y-2">
                <div className="font-medium text-gray-700">📍 Localisation</div>
                <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-2">
                    <MultiSelect
                        options={locationOptions.cities}
                        values={filters.city ? filters.city.split(',') : []}
                        onChange={cities => setFilters(f => ({ ...f, city: cities.join(',') || undefined }))}
                        placeholder="Villes"
                        className=""
                    />
                    <MultiSelect
                        options={locationOptions.departments}
                        values={filters.department ? filters.department.split(',') : []}
                        onChange={departments => setFilters(f => ({ ...f, department: departments.join(',') || undefined }))}
                        placeholder="Départements"
                        className=""
                    />
                    <MultiSelect
                        options={locationOptions.regions}
                        values={filters.region ? filters.region.split(',') : []}
                        onChange={regions => setFilters(f => ({ ...f, region: regions.join(',') || undefined }))}
                        placeholder="Régions"
                        className=""
                    />
                    <MultiSelect
                        options={locationOptions.countries}
                        values={filters.country ? filters.country.split(',') : []}
                        onChange={countries => setFilters(f => ({ ...f, country: countries.join(',') || undefined }))}
                        placeholder="Pays"
                        className=""
                    />
                    <input 
                        className="px-3 py-2 border rounded-lg" 
                        placeholder="Recherche générale" 
                        value={filters.q || ''} 
                        onChange={e => setFilters(f => ({ ...f, q: e.target.value }))} 
                    />
                </div>
            </div>

            {/* Filtres numériques */}
            <div className="space-y-2">
                <div className="font-medium text-gray-700">🔢 Critères</div>
                <div className="grid sm:grid-cols-3 lg:grid-cols-8 gap-2">
                    <div className="lg:col-span-2 grid grid-cols-2 gap-2">
                        <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Prix min" value={filters.price_min || ''} onChange={e => setFilters(f => ({ ...f, price_min: e.target.value }))} />
                        <input type="number" className="px-3 py-2 border rounded-lg" placeholder="Prix max" value={filters.price_max || ''} onChange={e => setFilters(f => ({ ...f, price_max: e.target.value }))} />
                    </div>
                    <select className="px-3 py-2 border rounded-lg" value={filters.rating_min || ''} onChange={e => setFilters(f => ({ ...f, rating_min: e.target.value }))}>
                        <option value="">Note min</option>
                        {ratingOptions.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                    <select className="px-3 py-2 border rounded-lg" value={filters.reviews_min || ''} onChange={e => setFilters(f => ({ ...f, reviews_min: e.target.value }))}>
                        <option value="">Avis min</option>
                        {reviewsOptions.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                    <select className="px-3 py-2 border rounded-lg" value={filters.bedrooms_min || ''} onChange={e => setFilters(f => ({ ...f, bedrooms_min: e.target.value }))}>
                        <option value="">Chambres min</option>
                        {bedroomsOptions.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                    <select className="px-3 py-2 border rounded-lg" value={filters.beds_min || ''} onChange={e => setFilters(f => ({ ...f, beds_min: e.target.value }))}>
                        <option value="">Lits min</option>
                        {bedsOptions.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                    <select className="px-3 py-2 border rounded-lg" value={filters.bathrooms_min || ''} onChange={e => setFilters(f => ({ ...f, bathrooms_min: e.target.value }))}>
                        <option value="">Sdb min</option>
                        {bathroomsOptions.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                    <select className="px-3 py-2 border rounded-lg" value={filters.guests_min || ''} onChange={e => setFilters(f => ({ ...f, guests_min: e.target.value }))}>
                        <option value="">Voyageurs min</option>
                        {guestsOptions.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                </div>
                <div className="flex gap-4 text-sm">
                    <label className="inline-flex items-center gap-2">
                        <input type="checkbox" checked={!!filters.superhost} onChange={e => setFilters(f => ({ ...f, superhost: e.target.checked }))} />
                        <span>Superhôte</span>
                    </label>
                    <label className="inline-flex items-center gap-2">
                        <input type="checkbox" checked={!!filters.guest_favorite} onChange={e => setFilters(f => ({ ...f, guest_favorite: e.target.checked }))} />
                        <span>Coup de cœur</span>
                    </label>
                </div>
            </div>

            {/* Amenities regroupées */}
            <div className="space-y-2">
                <div className="flex items-center justify-between">
                    <div className="font-medium text-gray-700">🏠 Équipements</div>
                    <div className="flex items-center gap-3 text-sm">
                        <label className="inline-flex items-center gap-2">
                            <input type="radio" name="amode" checked={(filters.amenities_mode || 'any') === 'any'} onChange={() => setFilters(f => ({ ...f, amenities_mode: 'any' }))} />
                            <span>Au moins un</span>
                        </label>
                        <label className="inline-flex items-center gap-2">
                            <input type="radio" name="amode" checked={(filters.amenities_mode || 'any') === 'all'} onChange={() => setFilters(f => ({ ...f, amenities_mode: 'all' }))} />
                            <span>Tous</span>
                        </label>
                    </div>
                </div>
                
                {/* Équipements sélectionnés */}
                {amSelected.length > 0 && (
                    <div className="space-y-1">
                        <div className="text-sm font-medium text-gray-600">
                            Sélectionnés ({amSelected.length})
                        </div>
                        <div className="flex flex-wrap gap-1 p-2 bg-gray-50 border rounded-lg max-h-20 overflow-auto">
                            {amSelected.map(amenityName => (
                                <button
                                    key={amenityName}
                                    type="button"
                                    onClick={() => toggleAmenity(amenityName)}
                                    className="inline-flex items-center gap-1 text-xs px-2 py-1 bg-black text-white rounded-full hover:bg-gray-800"
                                    title="Cliquer pour désélectionner"
                                >
                                    {amenityName}
                                    <span className="text-xs">×</span>
                                </button>
                            ))}
                        </div>
                    </div>
                )}
                
                <div className="border rounded-lg">
                    {/* Header avec toggle pour réduire/agrandir la section complète */}
                    <button
                        type="button"
                        onClick={() => setAmenitiesExpanded(!amenitiesExpanded)}
                        className="w-full flex items-center justify-between p-2 border-b bg-gray-50 hover:bg-gray-100 transition-colors"
                    >
                        <span className="text-sm font-medium">Choisir des équipements</span>
                        <span className="text-sm text-gray-500">{amenitiesExpanded ? '▲' : '▼'}</span>
                    </button>
                    
                    {amenitiesExpanded && (
                        <div className="space-y-1">
                            {/* Contrôles pour tous les groupes */}
                            <div className="flex items-center justify-between p-2 border-b bg-gray-25">
                                <span className="text-xs text-gray-600">Gérer les groupes :</span>
                                <button
                                    type="button"
                                    onClick={() => setExpandedGroups(prev => {
                                        const allExpanded = Object.keys(groupedAmenities).every(key => prev[key])
                                        const newState = {}
                                        Object.keys(groupedAmenities).forEach(key => {
                                            newState[key] = !allExpanded
                                        })
                                        return newState
                                    })}
                                    className="text-xs text-blue-600 hover:text-blue-800"
                                >
                                    {Object.keys(groupedAmenities).every(key => expandedGroups[key]) ? 'Tout réduire' : 'Tout développer'}
                                </button>
                            </div>
                            
                            <div className="max-h-48 overflow-auto">
                                {Object.entries(groupedAmenities).map(([groupName, groupAmenities]) => (
                                    <div key={groupName}>
                                        <button
                                            type="button"
                                            onClick={() => toggleGroup(groupName)}
                                            className="w-full flex items-center justify-between p-2 text-left hover:bg-gray-50 text-sm"
                                        >
                                            <span>{groupName} ({groupAmenities.length})</span>
                                            <span className="text-xs text-gray-500">{expandedGroups[groupName] ? '−' : '+'}</span>
                                        </button>
                                        {expandedGroups[groupName] && (
                                            <div className="px-4 pb-2 bg-gray-25">
                                                <div className="flex flex-wrap gap-1">
                                                    {groupAmenities.map(a => (
                                                        <button
                                                            key={a.id}
                                                            type="button"
                                                            onClick={() => toggleAmenity(a.name)}
                                                            className={`text-xs px-2 py-1 rounded-full border transition-colors ${amSelected.includes(a.name) ? 'bg-blue-100 text-blue-800 border-blue-300' : 'bg-white hover:bg-gray-100 border-gray-300'}`}
                                                        >
                                                            {a.name}
                                                        </button>
                                                    ))}
                                                </div>
                                            </div>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            </div>

            <div className="flex items-center justify-between gap-2 pt-2 border-t">
                <button 
                    onClick={() => { setFilters(f => ({ ...f, amenities: amSelected })); apply(); }} 
                    className="px-4 py-2 rounded-lg bg-black text-white font-medium"
                >
                    Appliquer les filtres
                </button>
                <button 
                    onClick={() => { setFilters({}); setAmSelected([]); apply(); }} 
                    className="px-4 py-2 rounded-lg border font-medium"
                >
                    Réinitialiser
                </button>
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

function SelectedListingCard({ listing, onClose }) {
    if (!listing) return null
    
    const { id, title, url, price_amount, price_currency, rating, reviews_count, guests, bedrooms, beds, bathrooms, city, department, region, images = [], amenities = [] } = listing
    
    return (
        <div className="bg-white border rounded-xl overflow-hidden shadow-lg">
            <div className="flex items-center justify-between p-3 border-b">
                <h3 className="font-semibold text-lg">Logement sélectionné</h3>
                <button 
                    onClick={onClose}
                    className="w-8 h-8 flex items-center justify-center rounded-full hover:bg-gray-100"
                    title="Fermer"
                >
                    ×
                </button>
            </div>
            <div className="p-3 space-y-3">
                <div className="h-auto">
                    <Carousel images={images.length ? images.map(img => typeof img === 'string' ? img : img.url) : (listing.image_url ? [listing.image_url] : [])} />
                </div>
                <div className="space-y-2">
                    <div className="font-medium text-lg line-clamp-2">{title}</div>
                    <div className="text-gray-600">{[city, department, region].filter(Boolean).join(' · ')}</div>
                    <div className="text-sm">{guests ?? '—'} voyageurs · {bedrooms ?? '—'} ch · {beds ?? '—'} lits · {bathrooms ?? '—'} sdb</div>
                    <div className="flex flex-wrap gap-1">
                        {amenities.slice(0, 8).map((a, i) => (
                            <span key={i} className="text-xs bg-gray-100 px-2 py-1 rounded-full">{a}</span>
                        ))}
                    </div>
                    <div className="flex justify-between items-center pt-2">
                        <div className="font-semibold text-xl">{price_amount != null ? `${price_amount} ${price_currency || 'EUR'}` : '—'}</div>
                        <div className="text-gray-600">{rating != null ? `★ ${Number(rating).toFixed(2)} (${reviews_count ?? 0})` : '—'}</div>
                    </div>
                    {url && (
                        <div className="pt-2">
                            <a
                                href={url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
                            >
                                Voir sur Airbnb <span aria-hidden>↗︎</span>
                            </a>
                        </div>
                    )}
                </div>
            </div>
        </div>
    )
}

function MapViewContainer({ geo }) {
    const [selectedListing, setSelectedListing] = useState(null)
    const [loading, setLoading] = useState(false)
    
    const handleSelectOnMap = async (listingId) => {
        if (loading) return
        
        setLoading(true)
        try {
            const response = await axios.get(`${API}/api/listings/${listingId}`)
            setSelectedListing(response.data)
        } catch (error) {
            console.error('Erreur lors du chargement du logement:', error)
            const fallbackListing = geo.find(g => g.id === listingId)
            if (fallbackListing) {
                setSelectedListing(fallbackListing)
            }
        } finally {
            setLoading(false)
        }
    }
    
    const handleCloseCard = () => {
        setSelectedListing(null)
    }
    
    return (
        <div className="grid lg:grid-cols-2 gap-4 p-3">
            <div className="order-2 lg:order-1">
                <MapView points={geo} onSelect={handleSelectOnMap} />
            </div>
            <div className="order-1 lg:order-2 space-y-4">
                {loading && (
                    <div className="bg-white border rounded-xl p-6 text-center">
                        <div className="text-gray-500">Chargement du logement...</div>
                    </div>
                )}
                {!loading && selectedListing && (
                    <SelectedListingCard 
                        listing={selectedListing} 
                        onClose={handleCloseCard} 
                    />
                )}
                {!loading && !selectedListing && (
                    <div className="bg-gray-50 border-2 border-dashed border-gray-300 rounded-xl p-6 text-center">
                        <div className="text-gray-500 mb-2">📍 Cliquez sur un marqueur</div>
                        <div className="text-sm text-gray-400">Sélectionnez un logement sur la carte pour voir ses détails ici</div>
                    </div>
                )}
            </div>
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
                    // En vue carte, changement de page en AJAX sans recharger
                    if (view === 'map') {
                        // Changer de page silencieusement
                        setPage(targetPage)
                        
                        // Attendre le chargement AJAX, puis scroller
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
                        }, 300) // Délai réduit pour l'AJAX
                    } else {
                        // En vue liste/grille, changement normal avec rechargement
                        setPage(targetPage)
                        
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
                        }, 500)
                    }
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
            if (k === 'amenities' && Array.isArray(v) && v.length) p[k] = v.join('||')
            else p[k] = v
        }
        return p
    }, [applied, sortField, sortDir, page, perPage])

    const { items, total, loading } = useListings(params, view === 'map')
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
            {!loading && view === 'map' && <MapViewContainer geo={geo} />}

            {!loading && view !== 'map' && <Pagination page={page} perPage={perPage} total={total} onChange={setPage} />}
        </div>
    )
}