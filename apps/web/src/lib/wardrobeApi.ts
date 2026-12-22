import api from "@/lib/api";
import { clothingData, ClothingCategory, ClothingItem } from "@/data/clothingData";

export const OUTFIT_SLOTS = ["head", "top", "bottom", "feet", "accessories"] as const;
export type OutfitSlot = (typeof OUTFIT_SLOTS)[number];

export interface ApiWardrobeItem {
    id: number;
    user_id: number;
    name: string;
    category: ClothingItem["category"];
    image: string;
    color: string;
    size: string;
    brand: string;
    last_worn?: string | null;
}

export type WardrobeItemInput = Omit<ClothingItem, "id">;

export interface OutfitSlotIds {
    head: number | null;
    top: number | null;
    bottom: number | null;
    feet: number | null;
    accessories: number | null;
}

export type ApiOutfit = Record<OutfitSlot, ApiWardrobeItem | null>;

export interface ApiOutfitDetail extends ApiOutfit {
    id: number;
    user_id: number;
    name: string | null;
    is_active: boolean;
    created_at?: string | null;
    updated_at?: string | null;
}

export interface SavedOutfit {
    id: number;
    name: string | null;
    isActive: boolean;
    outfit: OutfitLike;
}

export type OutfitLike = Partial<Record<OutfitSlot, ClothingItem | null | undefined>>;

export function mapApiItemToClothingItem(item: ApiWardrobeItem): ClothingItem {
    return {
        id: String(item.id),
        name: item.name,
        category: item.category,
        image: item.image,
        color: item.color,
        size: item.size,
        brand: item.brand,
        lastWorn: item.last_worn ?? undefined,
    };
}

export function toWardrobeItemInput(item: ClothingItem): WardrobeItemInput {
    return {
        name: item.name,
        category: item.category,
        image: item.image,
        color: item.color,
        size: item.size,
        brand: item.brand,
        lastWorn: item.lastWorn,
    };
}

function toApiItemPayload(item: WardrobeItemInput) {
    return {
        name: item.name,
        category: item.category,
        image: item.image,
        color: item.color,
        size: item.size,
        brand: item.brand,
        last_worn: item.lastWorn ?? null,
    };
}

export function groupItemsIntoCategories(items: ClothingItem[]): ClothingCategory[] {
    return clothingData.map((category) => ({
        name: category.name,
        icon: category.icon,
        items: items.filter((item) => item.category === category.name),
    }));
}

export function mapApiOutfitToState(outfit: ApiOutfit): OutfitLike {
    const state: OutfitLike = {};
    for (const slot of OUTFIT_SLOTS) {
        const item = outfit[slot];
        if (item) {
            state[slot] = mapApiItemToClothingItem(item);
        }
    }
    return state;
}

export function stateToOutfitSlotIds(outfit: OutfitLike): OutfitSlotIds {
    const payload = {} as OutfitSlotIds;
    for (const slot of OUTFIT_SLOTS) {
        const item = outfit[slot];
        payload[slot] = item ? Number(item.id) : null;
    }
    return payload;
}

export async function fetchWardrobeItems(): Promise<ClothingItem[]> {
    const response = await api.get<ApiWardrobeItem[]>("/wardrobe/items");
    return response.data.map(mapApiItemToClothingItem);
}

export async function seedWardrobe(items: ClothingItem[]): Promise<ClothingItem[]> {
    const response = await api.post<ApiWardrobeItem[]>("/wardrobe/seed", {
        items: items.map((item) => toApiItemPayload(toWardrobeItemInput(item))),
    });
    return response.data.map(mapApiItemToClothingItem);
}

export async function createWardrobeItem(item: WardrobeItemInput): Promise<ClothingItem> {
    const response = await api.post<ApiWardrobeItem>(
        "/wardrobe/items",
        toApiItemPayload(item)
    );
    return mapApiItemToClothingItem(response.data);
}

export async function updateWardrobeItem(
    itemId: number,
    updates: Partial<WardrobeItemInput>
): Promise<ClothingItem> {
    const payload: Record<string, unknown> = {};
    if (updates.name !== undefined) payload.name = updates.name;
    if (updates.category !== undefined) payload.category = updates.category;
    if (updates.image !== undefined) payload.image = updates.image;
    if (updates.color !== undefined) payload.color = updates.color;
    if (updates.size !== undefined) payload.size = updates.size;
    if (updates.brand !== undefined) payload.brand = updates.brand;
    if (updates.lastWorn !== undefined) payload.last_worn = updates.lastWorn;

    const response = await api.put<ApiWardrobeItem>(`/wardrobe/items/${itemId}`, payload);
    return mapApiItemToClothingItem(response.data);
}

export async function deleteWardrobeItem(itemId: number): Promise<void> {
    await api.delete(`/wardrobe/items/${itemId}`);
}

export async function fetchOutfit(): Promise<OutfitLike> {
    const response = await api.get<ApiOutfit>("/wardrobe/outfit");
    return mapApiOutfitToState(response.data);
}

export async function saveOutfit(outfit: OutfitLike): Promise<OutfitLike> {
    const response = await api.put<ApiOutfit>(
        "/wardrobe/outfit",
        stateToOutfitSlotIds(outfit)
    );
    return mapApiOutfitToState(response.data);
}

function mapApiOutfitDetail(detail: ApiOutfitDetail): SavedOutfit {
    return {
        id: detail.id,
        name: detail.name,
        isActive: detail.is_active,
        outfit: mapApiOutfitToState(detail),
    };
}

export async function fetchOutfits(): Promise<SavedOutfit[]> {
    const response = await api.get<ApiOutfitDetail[]>("/wardrobe/outfits");
    return response.data.map(mapApiOutfitDetail);
}

export async function createOutfit(
    outfit: OutfitLike,
    name?: string | null
): Promise<SavedOutfit> {
    const response = await api.post<ApiOutfitDetail>("/wardrobe/outfits", {
        name: name ?? null,
        ...stateToOutfitSlotIds(outfit),
    });
    return mapApiOutfitDetail(response.data);
}

export async function replaceOutfit(
    outfitId: number,
    outfit: OutfitLike,
    name?: string | null
): Promise<SavedOutfit> {
    const response = await api.put<ApiOutfitDetail>(`/wardrobe/outfits/${outfitId}`, {
        ...(name !== undefined ? { name } : {}),
        ...stateToOutfitSlotIds(outfit),
    });
    return mapApiOutfitDetail(response.data);
}

export async function patchOutfit(
    outfitId: number,
    updates: { name?: string | null; slots?: OutfitLike }
): Promise<SavedOutfit> {
    const payload: Record<string, unknown> = {};
    if (updates.name !== undefined) {
        payload.name = updates.name;
    }
    if (updates.slots) {
        for (const slot of OUTFIT_SLOTS) {
            if (slot in updates.slots) {
                const item = updates.slots[slot];
                payload[slot] = item ? Number(item.id) : null;
            }
        }
    }

    const response = await api.patch<ApiOutfitDetail>(
        `/wardrobe/outfits/${outfitId}`,
        payload
    );
    return mapApiOutfitDetail(response.data);
}

export async function deleteOutfit(outfitId: number): Promise<void> {
    await api.delete(`/wardrobe/outfits/${outfitId}`);
}

export async function activateOutfit(outfitId: number): Promise<SavedOutfit> {
    const response = await api.post<ApiOutfitDetail>(
        `/wardrobe/outfits/${outfitId}/activate`
    );
    return mapApiOutfitDetail(response.data);
}
