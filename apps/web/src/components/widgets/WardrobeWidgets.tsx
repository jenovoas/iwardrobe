"use client";

import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { clothingData, ClothingCategory, ClothingItem } from '@/data/clothingData';
import { HandPosition } from '@/hooks/useHandGestures';
import { useAmbientLight } from '@/hooks/useAmbientLight';

interface WardrobeWidgetsProps {
    handPosition?: HandPosition | null;
    isPointing?: boolean;
    onItemSelect?: (item: ClothingItem) => void;
    swipeDirection?: "left" | "right" | "up" | "down" | null;
    videoRef?: React.RefObject<HTMLVideoElement | null>;
    isFocused?: boolean;
    categories?: ClothingCategory[];
}

const WardrobeWidgets: React.FC<WardrobeWidgetsProps> = ({
    handPosition,
    isPointing,
    onItemSelect,
    swipeDirection,
    videoRef,
    isFocused = false,
    categories
}) => {
    const [selectedCategoryIndex, setSelectedCategoryIndex] = useState(0);
    const [expandedCategory, setExpandedCategory] = useState<string | null>(null);
    const [hoveredItemId, setHoveredItemId] = useState<string | null>(null);

    // Detect ambient light and get adaptive color scheme
    const { lightLevel, colorScheme, isMounted } = useAmbientLight(videoRef);
    const categoryList = categories ?? clothingData;

    // Handle swipe navigation between categories
    useEffect(() => {
        if (swipeDirection === "left") {
            // eslint-disable-next-line react-hooks/set-state-in-effect
            setSelectedCategoryIndex(prev =>
                prev < categoryList.length - 1 ? prev + 1 : 0
            );
        } else if (swipeDirection === "right") {
            setSelectedCategoryIndex(prev =>
                prev > 0 ? prev - 1 : categoryList.length - 1
            );
        }
    }, [swipeDirection, categoryList]);

    // Detect hover with hand position
    useEffect(() => {
        if (!handPosition || !isPointing) {
            // eslint-disable-next-line react-hooks/set-state-in-effect
            setHoveredItemId(null);
            return;
        }

        // Widget area is on the left side (approximately x: 0-0.25, y: 0.2-0.8)
        if (handPosition.x > 0.25) {
            setHoveredItemId(null);
            return;
        }

        // Calculate which item is being pointed at
        const widgetStartY = 0.2;
        const widgetEndY = 0.8;
        const relativeY = (handPosition.y - widgetStartY) / (widgetEndY - widgetStartY);

        if (relativeY >= 0 && relativeY <= 1) {
            if (expandedCategory) {
                // Pointing at expanded items
                const category = categoryList.find(cat => cat.name === expandedCategory);
                if (category) {
                    const itemIndex = Math.floor(relativeY * category.items.length);
                    if (itemIndex >= 0 && itemIndex < category.items.length) {
                        setHoveredItemId(category.items[itemIndex].id);
                    }
                }
            } else {
                // Pointing at categories
                const categoryIndex = Math.floor(relativeY * categoryList.length);
                if (categoryIndex >= 0 && categoryIndex < categoryList.length) {
                    setSelectedCategoryIndex(categoryIndex);
                }
            }
        }
    }, [handPosition, isPointing, expandedCategory, categoryList]);

    const handleCategoryClick = useCallback((category: ClothingCategory) => {
        setExpandedCategory(prev => prev === category.name ? null : category.name);
    }, []);

    const handleItemClick = useCallback((item: ClothingItem) => {
        if (onItemSelect) {
            onItemSelect(item);
        }
    }, [onItemSelect]);

    return (
        <div className={`mt-4 space-y-2 w-full max-w-[220px] transition-all duration-300 pointer-events-auto ${isFocused ? 'scale-105 ring-2 ring-white/30 rounded-xl p-2 bg-white/5' : 'opacity-80'}`}>
            <WardrobeList
                categories={categoryList}
                selectedCategoryIndex={selectedCategoryIndex}
                expandedCategory={expandedCategory}
                hoveredItemId={hoveredItemId}
                isMounted={isMounted}
                colorScheme={colorScheme}
                onCategoryClick={handleCategoryClick}
                onItemSelect={handleItemClick}
                swipeDirection={swipeDirection}
            />

            {/* Gesture Hint */}
            {isPointing && (
                <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0 }}
                    className={`mt-4 p-2 rounded-xl text-xs text-center transition-all duration-500 backdrop-blur-md ${!isMounted
                        ? 'bg-white/20 border border-white/30'
                        : lightLevel === 'bright'
                            ? 'bg-gray-900/80 border border-gray-700/80'
                            : lightLevel === 'normal'
                                ? 'bg-white/20 border border-white/30'
                                : 'bg-white/20 border border-white/30'
                        }`}
                >
                    👆 Apunta para seleccionar
                </motion.div>
            )}

            {/* Light Mode Indicator */}
            {isMounted && (
                <motion.div
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.8 }}
                    className={`mt-2 p-2 rounded-xl text-xs text-center transition-all duration-500 ${lightLevel === 'dark'
                        ? 'bg-gray-800/60 border border-gray-600/40'
                        : lightLevel === 'bright'
                            ? 'bg-yellow-500/30 border border-yellow-400/50'
                            : 'bg-white/20 border border-white/30'
                        }`}
                >
                    {lightLevel === 'dark' && '🌙 Modo Oscuro'}
                    {lightLevel === 'normal' && '💡 Modo Normal'}
                    {lightLevel === 'bright' && '☀️ Modo Brillante'}
                </motion.div>
            )}
        </div>
    );
}

interface WardrobeListProps {
    categories: ClothingCategory[];
    selectedCategoryIndex: number;
    expandedCategory: string | null;
    hoveredItemId: string | null;
    isMounted: boolean;
    colorScheme: ReturnType<typeof useAmbientLight>['colorScheme'];
    onCategoryClick: (category: ClothingCategory) => void;
    onItemSelect: (item: ClothingItem) => void;
    swipeDirection: "left" | "right" | "up" | "down" | null | undefined;
}

// Memoized list component to prevent re-renders on hand position update
const WardrobeList = React.memo(({
    categories,
    selectedCategoryIndex,
    expandedCategory,
    hoveredItemId,
    isMounted,
    colorScheme,
    onCategoryClick,
    onItemSelect,
    swipeDirection
}: WardrobeListProps) => {
    // Refs for scroll containers of each category
    const categoryRefs = React.useRef<{ [key: string]: HTMLDivElement | null }>({});

    // Handle scroll on swipe
    useEffect(() => {
        if (!expandedCategory || !swipeDirection) return;

        const container = categoryRefs.current[expandedCategory];
        if (container) {
            const scrollAmount = 120; // Approximately 2 items height
            if (swipeDirection === "up") {
                // Swipe UP -> Scroll DOWN (drag content up)
                container.scrollBy({ top: scrollAmount, behavior: "smooth" });
            } else if (swipeDirection === "down") {
                // Swipe DOWN -> Scroll UP (drag content down)
                container.scrollBy({ top: -scrollAmount, behavior: "smooth" });
            }
        }
    }, [swipeDirection, expandedCategory]);

    return (
        <>
            {categories.map((category, index) => {
                const isSelected = index === selectedCategoryIndex;
                const isExpanded = expandedCategory === category.name;

                return (
                    <div key={category.name}>
                        <motion.div
                            initial={{ opacity: 0, x: -20 }}
                            animate={{ opacity: 1, x: 0 }}
                            transition={{ delay: 0.6 + (index * 0.1) }}
                            onClick={() => onCategoryClick(category)}
                            className={`
                                flex items-center justify-between p-3 rounded-xl border 
                                transition-all duration-500 cursor-pointer group relative
                                ${!isMounted
                                    ? isSelected
                                        ? `${colorScheme.categorySelectedBg} ${colorScheme.categorySelectedBorder}`
                                        : 'bg-white/5 border-white/5 hover:bg-white/10'
                                    : isSelected
                                        ? `${colorScheme.categorySelectedBg} ${colorScheme.categorySelectedBorder}`
                                        : `${colorScheme.categoryBg} ${colorScheme.categoryBorder} ${colorScheme.categoryBgHover}`
                                }
                                ${isExpanded ? (isMounted ? colorScheme.categoryExpandedBg : 'bg-white/15') : ''}
                            `}
                        >
                            {/* Selection indicator */}
                            {isSelected && (
                                <motion.div
                                    layoutId="category-selector"
                                    className={`absolute left-0 top-0 bottom-0 w-1 ${isMounted ? colorScheme.accentColor : 'bg-white/30'} rounded-l-lg`}
                                    initial={false}
                                    transition={{ type: "spring", stiffness: 300, damping: 30 }}
                                />
                            )}

                            <div className="flex items-center gap-3 ml-2">
                                <span className={`text-2xl transition-transform ${isSelected ? 'scale-125' : 'group-hover:scale-110'}`}>
                                    {category.icon}
                                </span>
                                <span className={`text-sm font-light ${isSelected ? 'font-medium' : (isMounted ? colorScheme.textOpacity : 'opacity-80')}`}>
                                    {category.name}
                                </span>
                            </div>
                            <div className="flex items-center gap-2">
                                <span className={`text-xs font-bold opacity-60 ${isMounted ? colorScheme.indicatorBg : 'bg-white/10'} px-2 py-0.5 rounded-full`}>
                                    {category.items.length}
                                </span>
                                <motion.span
                                    animate={{ rotate: isExpanded ? 180 : 0 }}
                                    transition={{ duration: 0.3 }}
                                    className="text-xs opacity-60"
                                >
                                    ▼
                                </motion.span>
                            </div>
                        </motion.div>

                        {/* Expanded Items */}
                        <AnimatePresence>
                            {isExpanded && (
                                <motion.div
                                    initial={{ x: -50, opacity: 0 }}
                                    animate={{ x: 0, opacity: 1 }}
                                    exit={{ x: -50, opacity: 0 }}
                                    transition={{ duration: 0.3 }}
                                    className="overflow-hidden"
                                >
                                    <div
                                        ref={(el) => { categoryRefs.current[category.name] = el; }}
                                        className="ml-4 mt-2 space-y-1 max-h-[220px] overflow-y-auto pr-1 customize-scrollbar"
                                        style={{ scrollbarWidth: 'thin', scrollbarColor: 'rgba(255,255,255,0.2) transparent' }}
                                    >
                                        {category.items.map((item) => {
                                            const isHovered = hoveredItemId === item.id;

                                            return (
                                                <motion.div
                                                    key={item.id}
                                                    initial={{ opacity: 0, x: -10 }}
                                                    animate={{ opacity: 1, x: 0 }}
                                                    onClick={() => onItemSelect(item)}
                                                    className={`
                                                        flex items-center justify-between p-2 rounded-md
                                                        transition-all duration-500 cursor-pointer
                                                        ${!isMounted
                                                            ? isHovered
                                                                ? `${colorScheme.itemHoveredBg} border ${colorScheme.itemHoveredBorder}`
                                                                : 'bg-white/5 hover:bg-white/10'
                                                            : isHovered
                                                                ? `${colorScheme.itemHoveredBg} border ${colorScheme.itemHoveredBorder}`
                                                                : `${colorScheme.itemBg} ${colorScheme.itemBgHover}`
                                                        }
                                                    `}
                                                >
                                                    <div className="flex items-center gap-2">
                                                        <div className={`w-2 h-2 rounded-full transition-colors duration-500 ${isHovered ? (isMounted ? colorScheme.accentColor : 'bg-white/40') : 'bg-white/20'}`} />
                                                        <span className={`text-xs ${isMounted ? colorScheme.textOpacity : 'opacity-80'}`}>{item.name}</span>
                                                    </div>
                                                    <span className="text-[10px] opacity-50">{item.color}</span>
                                                </motion.div>
                                            );
                                        })}
                                    </div>
                                </motion.div>
                            )}
                        </AnimatePresence>
                    </div>
                );
            })}
        </>
    );
});

WardrobeList.displayName = 'WardrobeList';

export default WardrobeWidgets;
