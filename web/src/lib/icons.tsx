import {
  Briefcase,
  Bus,
  Car,
  Dumbbell,
  Film,
  Gift,
  GraduationCap,
  HandHeart,
  HeartPulse,
  Home,
  PiggyBank,
  Plane,
  Receipt,
  Repeat,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  Tag,
  Users,
  Utensils,
  type LucideIcon,
} from "lucide-react";

const ICON_MAP: Record<string, LucideIcon> = {
  utensils: Utensils,
  bag: ShoppingBag,
  bus: Bus,
  repeat: Repeat,
  film: Film,
  home: Home,
  receipt: Receipt,
  car: Car,
  plane: Plane,
  users: Users,
  "heart-pulse": HeartPulse,
  "graduation-cap": GraduationCap,
  "shopping-cart": ShoppingCart,
  gift: Gift,
  dumbbell: Dumbbell,
  sparkles: Sparkles,
  briefcase: Briefcase,
  "hand-heart": HandHeart,
  tag: Tag,
  "piggy-bank": PiggyBank,
};

const SLUG_ICON_MAP: Record<string, LucideIcon> = {
  "food-drink": Utensils,
  shopping: ShoppingBag,
  transport: Bus,
  subscriptions: Repeat,
  entertainment: Film,
  home: Home,
  "bills-fees": Receipt,
  car: Car,
  travel: Plane,
  "family-personal": Users,
  healthcare: HeartPulse,
  education: GraduationCap,
  groceries: ShoppingCart,
  gifts: Gift,
  "sport-hobbies": Dumbbell,
  beauty: Sparkles,
  work: Briefcase,
  donations: HandHeart,
  other: Tag,
  saved: PiggyBank,
};

export function getCategoryIcon(iconKey?: string, slug?: string): LucideIcon {
  if (iconKey && ICON_MAP[iconKey]) return ICON_MAP[iconKey];
  if (slug && SLUG_ICON_MAP[slug]) return SLUG_ICON_MAP[slug];
  return Tag;
}

export function CategoryIcon({
  icon,
  slug,
  size = 16,
  className = "",
}: {
  icon?: string;
  slug?: string;
  size?: number;
  className?: string;
}) {
  const Icon = getCategoryIcon(icon, slug);
  return <Icon size={size} strokeWidth={2} className={className} aria-hidden="true" />;
}
