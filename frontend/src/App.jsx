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

function useGeo(filters, enabled = true) {
    const [items, setItems] = useState([])
    useEffect(() => {
        if (!enabled) return
        
        // Construire les paramètres pour l'endpoint /api/geo avec tous les filtres
        const params = { limit: 2000 }
        
        // Ajouter tous les filtres disponibles
        for (const [key, value] of Object.entries(filters)) {
            if (value === '' || value == null) continue
            if (key === 'amenities' && Array.isArray(value) && value.length) {
                params[key] = value.join('||')
            } else if (value !== undefined && value !== null && value !== '') {
                params[key] = value
            }
        }
        
        axios.get(`${API}/api/geo`, { params })
            .then(r => setItems(r.data.items || []))
            .catch(() => setItems([]))
    }, [JSON.stringify(filters), enabled]) // Surveiller tous les filtres et l'état enabled
    return items
}

function FitBounds({ points, disabled = false }) {
    const map = useMap()
    const [hasInitialized, setHasInitialized] = useState(false)
    
    useEffect(() => {
        if (disabled || hasInitialized) return // Ne pas recentrer si désactivé ou déjà initialisé
        const coords = points.filter(p => p.lat != null && p.lng != null).map(p => [p.lat, p.lng])
        if (!coords.length) return
        map.fitBounds(L.latLngBounds(coords).pad(0.2))
        setHasInitialized(true) // Marquer comme initialisé
    }, [points, disabled, hasInitialized, map])
    return null
}

// Fonction utilitaire pour formatter l'affichage des prix avec fourchette
function formatPriceDisplay(priceAmount, priceMin, priceMax, priceCurrency = 'EUR') {
    if (priceAmount == null) return '—'
    
    const currency = priceCurrency || 'EUR'
    const currentPrice = `${priceAmount} ${currency}`
    
    // Si pas d'information sur les prix min/max, afficher seulement le prix actuel
    if (priceMin == null || priceMax == null) {
        return currentPrice
    }
    
    // Si le prix n'a pas varié, afficher seulement le prix actuel
    if (priceMin === priceMax || Math.abs(priceMin - priceMax) < 0.01) {
        return currentPrice
    }
    
    // Retourner juste le prix actuel, les détails seront dans un composant séparé
    return currentPrice
}

// Composant pour afficher les détails de prix avec une meilleure présentation
function PriceDetails({ priceAmount, priceMin, priceMax, priceCurrency = 'EUR', compact = false, allowToggle = false }) {
    const [isCompact, setIsCompact] = useState(compact)
    
    if (priceAmount == null) return <span className="text-gray-500">—</span>
    
    const currency = priceCurrency || 'EUR'
    const hasVariation = priceMin != null && priceMax != null && Math.abs(priceMin - priceMax) > 0.01
    
    if (!hasVariation) {
        return <span className="font-semibold">{priceAmount} {currency}</span>
    }
    
    const variation = priceMax - priceMin
    const variationPercent = Math.round((variation / priceMin) * 100)
    const trend = getPriceTrend(priceAmount, priceMin, priceMax)
    
    // Utiliser isCompact au lieu de compact pour la logique d'affichage
    const displayMode = allowToggle ? isCompact : compact
    
    if (displayMode) {
        // Mode compact
        return (
            <div className="flex flex-col items-start gap-1">
                <div className="flex items-center gap-1">
                    <span className="font-semibold text-xl">{priceAmount} {currency}</span>
                    {allowToggle && (
                        <button
                            onClick={() => setIsCompact(!isCompact)}
                            className="p-1 text-xs text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded ml-1"
                            title="Afficher les détails"
                        >
                            📊
                        </button>
                    )}
                </div>
                <div className="flex items-center gap-2 text-xs">
                    {trend && (
                        <span className={`px-2 py-1 rounded-full ${trend.color}`}>
                            {trend.label}
                        </span>
                    )}
                    <span className="text-gray-500" title={`Prix observés entre ${priceMin} et ${priceMax} ${currency}`}>
                        Fourchette: {priceMin}-{priceMax} {currency}
                    </span>
                </div>
            </div>
        )
    }
    
    // Mode détaillé
    return (
        <div className="flex flex-col gap-2">
            <div className="flex items-center gap-1">
                <span className="font-semibold text-xl">{priceAmount} {currency}</span>
                {allowToggle && (
                    <button
                        onClick={() => setIsCompact(!isCompact)}
                        className="p-1 text-xs text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded ml-1"
                        title="Mode compact"
                    >
                        📋
                    </button>
                )}
            </div>
            <div className="text-sm space-y-1">
                <div className="flex items-center justify-between">
                    <span className="text-gray-600">Prix minimum:</span>
                    <span className="font-medium text-green-600">{priceMin} {currency}</span>
                </div>
                <div className="flex items-center justify-between">
                    <span className="text-gray-600">Prix maximum:</span>
                    <span className="font-medium text-red-600">{priceMax} {currency}</span>
                </div>
                <div className="flex items-center justify-between">
                    <span className="text-gray-600">Variation:</span>
                    <span className="font-medium">±{variation} {currency} ({variationPercent}%)</span>
                </div>
                {trend && (
                    <div className="flex items-center justify-between">
                        <span className="text-gray-600">Position actuelle:</span>
                        <span className={`text-xs px-2 py-1 rounded-full ${trend.color}`}>
                            {trend.label}
                        </span>
                    </div>
                )}
            </div>
        </div>
    )
}

// Fonction utilitaire pour créer un lien Google Maps
function getGoogleMapsUrl(lat, lng, title) {
    if (!lat || !lng) return null
    return `https://www.google.com/maps/place/${lat},${lng}/@${lat},${lng},14z`
}

// Fonction pour obtenir l'indicateur de tendance des prix
function getPriceTrend(priceAmount, priceMin, priceMax) {
    if (priceAmount == null || priceMin == null || priceMax == null) return null
    if (Math.abs(priceMin - priceMax) < 0.01) return null
    
    const range = priceMax - priceMin
    const currentPosition = (priceAmount - priceMin) / range
    
    if (currentPosition <= 0.2) return { type: 'low', label: 'Prix bas', color: 'text-green-600 bg-green-100' }
    if (currentPosition >= 0.8) return { type: 'high', label: 'Prix élevé', color: 'text-red-600 bg-red-100' }
    return { type: 'average', label: 'Prix moyen', color: 'text-blue-600 bg-blue-100' }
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
    const { id, title, url, price_amount, price_min, price_max, price_currency, rating, reviews_count, guests, bedrooms, beds, bathrooms, city, department, region, images = [], amenities = [] } = item
    const priceTrend = getPriceTrend(price_amount, price_min, price_max)
    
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
                    <PriceDetails 
                        priceAmount={price_amount} 
                        priceMin={price_min} 
                        priceMax={price_max} 
                        priceCurrency={price_currency} 
                        compact={true}
                        allowToggle={true}
                    />
                    <div className="text-sm text-gray-600">{rating != null ? `★ ${Number(rating).toFixed(2)} (${reviews_count ?? 0})` : '—'}</div>
                </div>
                <div className="pt-2 flex items-center gap-2 flex-wrap">
                    {url && (
                        <a
                            href={url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 px-3 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 transition-colors visited:text-white"
                        >
                            Voir sur Airbnb <span aria-hidden>↗︎</span>
                        </a>
                    )}
                    {item.latitude && item.longitude && (
                        <a
                            href={getGoogleMapsUrl(item.latitude, item.longitude, title)}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 px-3 py-2 bg-green-600 text-white text-sm rounded-lg hover:bg-green-700 transition-colors visited:text-white"
                            title="Ouvrir dans Google Maps"
                        >
                            Google Maps 📍
                        </a>
                    )}
                </div>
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
                                <PriceDetails 
                                    priceAmount={item.price_amount} 
                                    priceMin={item.price_min} 
                                    priceMax={item.price_max} 
                                    priceCurrency={item.price_currency} 
                                    compact={true}
                                    allowToggle={true}
                                />
                                <div className="text-sm text-gray-600">{item.rating != null ? `★ ${Number(item.rating).toFixed(2)} (${item.reviews_count ?? 0})` : '—'}</div>
                            </div>
                            <div className="mt-2 flex items-center gap-2 flex-wrap">
                                {item.url && (
                                    <a
                                        href={item.url}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="inline-flex items-center gap-1 px-3 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 transition-colors visited:text-white"
                                    >
                                        Voir sur Airbnb <span aria-hidden>↗︎</span>
                                    </a>
                                )}
                                {item.latitude && item.longitude && (
                                    <a
                                        href={getGoogleMapsUrl(item.latitude, item.longitude, item.title)}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="inline-flex items-center gap-1 px-3 py-2 bg-green-600 text-white text-sm rounded-lg hover:bg-green-700 transition-colors visited:text-white"
                                        title="Ouvrir dans Google Maps"
                                    >
                                        Google Maps 📍
                                    </a>
                                )}
                            </div>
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
        <div className="h-[500px] lg:h-[800px]">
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
                                <div className="text-sm">
                                    <PriceDetails 
                                        priceAmount={p.price_amount} 
                                        priceMin={p.price_min} 
                                        priceMax={p.price_max} 
                                        priceCurrency={p.price_currency || 'EUR'} 
                                        compact={true}
                                        allowToggle={true}
                                    />
                                </div>
                                <div className="flex items-center gap-2 flex-wrap mt-2">
                                    <a
                                        className="inline-flex items-center gap-1 px-2 py-1 bg-blue-600 text-white text-xs rounded hover:bg-blue-700 transition-colors visited:text-white"
                                        href={p.url} target="_blank" rel="noreferrer"
                                    >
                                        Voir sur Airbnb <span aria-hidden>↗︎</span>
                                    </a>
                                    {p.lat && p.lng && (
                                        <a
                                            href={getGoogleMapsUrl(p.lat, p.lng, p.title)}
                                            target="_blank"
                                            rel="noreferrer"
                                            className="inline-flex items-center gap-1 px-2 py-1 bg-green-600 text-white text-xs rounded hover:bg-green-700 transition-colors visited:text-white"
                                            title="Ouvrir dans Google Maps"
                                        >
                                            Google Maps 📍
                                        </a>
                                    )}
                                </div>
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
                <div className="flex gap-4 text-sm">
                    <label className="inline-flex items-center gap-2">
                        <input type="checkbox" checked={!!filters.price_increased} onChange={e => setFilters(f => ({ ...f, price_increased: e.target.checked }))} />
                        <span>📈 Prix en hausse</span>
                    </label>
                    <label className="inline-flex items-center gap-2">
                        <input type="checkbox" checked={!!filters.price_decreased} onChange={e => setFilters(f => ({ ...f, price_decreased: e.target.checked }))} />
                        <span>📉 Prix en baisse</span>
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
    
    const { id, title, url, price_amount, price_min, price_max, price_currency, rating, reviews_count, guests, bedrooms, beds, bathrooms, city, department, region, images = [], amenities = [] } = listing
    const priceTrend = getPriceTrend(price_amount, price_min, price_max)
    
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
                    <div className="flex justify-between items-start pt-2">
                        <PriceDetails 
                            priceAmount={price_amount} 
                            priceMin={price_min} 
                            priceMax={price_max} 
                            priceCurrency={price_currency} 
                            compact={false} 
                            allowToggle={true}
                        />
                        <div className="text-gray-600 text-right">
                            {rating != null ? `★ ${Number(rating).toFixed(2)} (${reviews_count ?? 0})` : '—'}
                        </div>
                    </div>
                    <div className="pt-2 flex items-center gap-2 flex-wrap">
                        {url && (
                            <a
                                href={url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors visited:text-white"
                            >
                                Voir sur Airbnb <span aria-hidden>↗︎</span>
                            </a>
                        )}
                        {listing.latitude && listing.longitude && (
                            <a
                                href={getGoogleMapsUrl(listing.latitude, listing.longitude, title)}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors visited:text-white"
                                title="Ouvrir dans Google Maps"
                            >
                                Google Maps 📍
                            </a>
                        )}
                    </div>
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
            <div className="order-1 lg:order-1">
                <MapView points={geo} onSelect={handleSelectOnMap} />
            </div>
            <div className="order-2 lg:order-2 space-y-4">
                {selectedListing ? (
                    <div className="relative">
                        {loading && (
                            <div className="absolute inset-0 bg-white/80 backdrop-blur-sm z-10 flex items-center justify-center rounded-xl">
                                <div className="text-gray-500">Chargement...</div>
                            </div>
                        )}
                        <SelectedListingCard 
                            listing={selectedListing} 
                            onClose={handleCloseCard} 
                        />
                    </div>
                ) : (
                    <div className="bg-gray-50 border-2 border-dashed border-gray-300 rounded-xl p-6 text-center h-[500px] lg:h-[800px] flex flex-col items-center justify-center">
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

// Hook pour gérer les filtres dans l'URL
function useUrlFilters() {
    const [filters, setFiltersState] = useState({ amenities: [], amenities_mode: 'any' })
    const [view, setViewState] = useState('grid')
    const [sortField, setSortFieldState] = useState('price_amount')
    const [sortDir, setSortDirState] = useState('asc')
    const [initialized, setInitialized] = useState(false)
    
    // Lire les paramètres depuis l'URL au premier chargement
    useEffect(() => {
        const urlParams = new URLSearchParams(window.location.search)
        const newFilters = { amenities: [], amenities_mode: 'any' }
        
        // Restaurer les filtres depuis l'URL
        if (urlParams.get('city')) newFilters.city = urlParams.get('city')
        if (urlParams.get('region')) newFilters.region = urlParams.get('region')
        if (urlParams.get('department')) newFilters.department = urlParams.get('department')
        if (urlParams.get('country')) newFilters.country = urlParams.get('country')
        if (urlParams.get('q')) newFilters.q = urlParams.get('q')
        if (urlParams.get('price_min')) newFilters.price_min = urlParams.get('price_min')
        if (urlParams.get('price_max')) newFilters.price_max = urlParams.get('price_max')
        if (urlParams.get('rating_min')) newFilters.rating_min = urlParams.get('rating_min')
        if (urlParams.get('reviews_min')) newFilters.reviews_min = urlParams.get('reviews_min')
        if (urlParams.get('bedrooms_min')) newFilters.bedrooms_min = urlParams.get('bedrooms_min')
        if (urlParams.get('beds_min')) newFilters.beds_min = urlParams.get('beds_min')
        if (urlParams.get('bathrooms_min')) newFilters.bathrooms_min = urlParams.get('bathrooms_min')
        if (urlParams.get('guests_min')) newFilters.guests_min = urlParams.get('guests_min')
        if (urlParams.get('superhost')) newFilters.superhost = urlParams.get('superhost') === 'true'
        if (urlParams.get('guest_favorite')) newFilters.guest_favorite = urlParams.get('guest_favorite') === 'true'
        if (urlParams.get('price_increased')) newFilters.price_increased = urlParams.get('price_increased') === 'true'
        if (urlParams.get('price_decreased')) newFilters.price_decreased = urlParams.get('price_decreased') === 'true'
        if (urlParams.get('amenities')) newFilters.amenities = urlParams.get('amenities').split('||').filter(Boolean)
        if (urlParams.get('amenities_mode')) newFilters.amenities_mode = urlParams.get('amenities_mode')
        
        setFiltersState(newFilters)
        if (urlParams.get('view')) setViewState(urlParams.get('view'))
        if (urlParams.get('sort')) setSortFieldState(urlParams.get('sort'))
        if (urlParams.get('dir')) setSortDirState(urlParams.get('dir'))
        setInitialized(true)
    }, [])
    
    // Fonction pour mettre à jour l'URL
    const updateUrl = (newFilters, newView, newSort, newDir) => {
        const urlParams = new URLSearchParams()
        
        // Ajouter les filtres non vides à l'URL
        Object.entries(newFilters).forEach(([key, value]) => {
            if (value === '' || value == null || (Array.isArray(value) && !value.length)) return
            if (key === 'amenities' && Array.isArray(value)) {
                urlParams.set(key, value.join('||'))
            } else if (value !== undefined && value !== null && value !== '') {
                urlParams.set(key, String(value))
            }
        })
        
        if (newView !== 'grid') urlParams.set('view', newView)
        if (newSort !== 'price_amount') urlParams.set('sort', newSort)  
        if (newDir !== 'asc') urlParams.set('dir', newDir)
        
        const newUrl = window.location.pathname + (urlParams.toString() ? '?' + urlParams.toString() : '')
        window.history.replaceState({}, '', newUrl)
    }
    
    const setFilters = (newFilters) => {
        if (typeof newFilters === 'function') {
            setFiltersState(prev => {
                const updated = newFilters(prev)
                updateUrl(updated, view, sortField, sortDir)
                return updated
            })
        } else {
            setFiltersState(newFilters)
            updateUrl(newFilters, view, sortField, sortDir)
        }
    }
    
    const setView = (newView) => {
        setViewState(newView)
        updateUrl(filters, newView, sortField, sortDir)
    }
    
    const setSortField = (newSort) => {
        setSortFieldState(newSort)
        updateUrl(filters, view, newSort, sortDir)
    }
    
    const setSortDir = (newDir) => {
        setSortDirState(newDir)
        updateUrl(filters, view, sortField, newDir)
    }
    
    return { filters, setFilters, view, setView, sortField, setSortField, sortDir, setSortDir, initialized }
}

export default function App() {
    const { filters, setFilters, view, setView, sortField, setSortField, sortDir, setSortDir, initialized } = useUrlFilters()
    const [page, setPage] = useState(1)
    const [perPage, setPerPage] = useState(24)
    const [mapKeepFocus, setMapKeepFocus] = useState(false) // État pour préserver le focus de la carte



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
    const geo = useGeo(applied, initialized)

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