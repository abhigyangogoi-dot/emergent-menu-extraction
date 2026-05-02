import React, { useState } from "react";
import { Check, X, Download, CheckCircle2, Loader2, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import axios from "axios";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const ITEMS_PER_PAGE = 100;

export default function ApprovalView({ sessionId, items, onApprovalComplete }) {
  const [menuItems, setMenuItems] = useState(
    items.map(item => ({
      ...item,
      description: item.enhanced_description || item.description || "",
      allergens: [...(item.allergens || [])],
      suggested_allergens: item.suggested_allergens || [],
      dietary_tags: [...(item.dietary_tags || [])],
      suggested_dietary_tags: item.suggested_dietary_tags || [],
    }))
  );
  const [page, setPage] = useState(0);
  const [approving, setApproving] = useState(false);
  const [approved, setApproved] = useState(false);

  const totalPages = Math.ceil(menuItems.length / ITEMS_PER_PAGE);
  const pagedItems = menuItems.slice(page * ITEMS_PER_PAGE, (page + 1) * ITEMS_PER_PAGE);

  // Approve a suggested allergen (move from suggested to confirmed)
  const approveAllergen = (itemId, allergen) => {
    setMenuItems(prev => prev.map(item => {
      if (item.id === itemId) {
        return {
          ...item,
          allergens: [...item.allergens, allergen],
          suggested_allergens: item.suggested_allergens.filter(a => a !== allergen)
        };
      }
      return item;
    }));
  };

  // Remove a suggested allergen
  const removeAllergen = (itemId, allergen) => {
    setMenuItems(prev => prev.map(item => {
      if (item.id === itemId) {
        return { ...item, suggested_allergens: item.suggested_allergens.filter(a => a !== allergen) };
      }
      return item;
    }));
  };

  // Remove a confirmed allergen
  const removeConfirmedAllergen = (itemId, allergen) => {
    setMenuItems(prev => prev.map(item => {
      if (item.id === itemId) {
        return { ...item, allergens: item.allergens.filter(a => a !== allergen) };
      }
      return item;
    }));
  };

  // Approve dietary tag
  const approveDietaryTag = (itemId, tag) => {
    setMenuItems(prev => prev.map(item => {
      if (item.id === itemId) {
        return {
          ...item,
          dietary_tags: [...item.dietary_tags, tag],
          suggested_dietary_tags: item.suggested_dietary_tags.filter(t => t !== tag)
        };
      }
      return item;
    }));
  };

  // Remove suggested dietary tag
  const removeDietaryTag = (itemId, tag) => {
    setMenuItems(prev => prev.map(item => {
      if (item.id === itemId) {
        return { ...item, suggested_dietary_tags: item.suggested_dietary_tags.filter(t => t !== tag) };
      }
      return item;
    }));
  };

  // Remove confirmed dietary tag
  const removeConfirmedDietaryTag = (itemId, tag) => {
    setMenuItems(prev => prev.map(item => {
      if (item.id === itemId) {
        return { ...item, dietary_tags: item.dietary_tags.filter(t => t !== tag) };
      }
      return item;
    }));
  };

  // Approve all suggestions globally
  const approveAll = () => {
    setMenuItems(prev => prev.map(item => ({
      ...item,
      allergens: [...item.allergens, ...item.suggested_allergens],
      suggested_allergens: [],
      dietary_tags: [...item.dietary_tags, ...item.suggested_dietary_tags],
      suggested_dietary_tags: [],
    })));
    toast.success("All suggestions approved!");
  };

  const finalApprove = async () => {
    setApproving(true);
    try {
      const approvedItems = menuItems.map(item => ({
        id: item.id,
        category: item.category,
        name: item.name,
        description: item.description,
        price: item.price,
        dietary_tags: [...item.dietary_tags, ...item.suggested_dietary_tags],
        ingredients: item.ingredients,
        allergens: [...item.allergens, ...item.suggested_allergens],
        promotion_tags: item.promotion_tags || [],
        in_stock: item.in_stock !== false,
        variations: item.variations || "",
      }));
      await axios.put(`${API}/menu/${sessionId}/approve`, approvedItems);
      setApproved(true);
      toast.success("Menu approved and saved!");
    } catch (err) {
      toast.error("Failed to save. Please try again.");
    } finally {
      setApproving(false);
    }
  };

  const exportCSV = () => {
    const headers = ["category","name","description","price","dietary_tags","ingredients","allergens","promotion_tags","in_stock","variations"];
    const csvRows = [headers.join(",")];
    menuItems.forEach(item => {
      const allAllergens = [...(item.allergens || []), ...(item.suggested_allergens || [])];
      const allDietary = [...(item.dietary_tags || []), ...(item.suggested_dietary_tags || [])];
      const row = [
        `"${(item.category || '').replace(/"/g, '""')}"`,
        `"${(item.name || '').replace(/"/g, '""')}"`,
        `"${(item.description || '').replace(/"/g, '""')}"`,
        `"${(item.price || '').replace(/"/g, '""')}"`,
        `"${allDietary.join('; ')}"`,
        `"${(item.ingredients || '').replace(/"/g, '""')}"`,
        `"${allAllergens.join('; ')}"`,
        `"${(item.promotion_tags || []).join('; ')}"`,
        item.in_stock !== false ? "true" : "false",
        `"${(item.variations || '').replace(/"/g, '""')}"`,
      ];
      csvRows.push(row.join(","));
    });
    const blob = new Blob([csvRows.join("\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "enriched_menu.csv";
    a.click();
    URL.revokeObjectURL(url);
    toast.success("CSV exported!");
  };

  if (approved) {
    return (
      <div className="p-6 rounded-xl border border-stone-200 bg-white shadow-sm text-center py-16" data-testid="approval-success">
        <CheckCircle2 className="w-16 h-16 text-[#16A34A] mx-auto mb-4" />
        <h2 className="text-2xl font-semibold text-stone-900 font-['Outfit'] mb-2">Menu Approved!</h2>
        <p className="text-stone-600 mb-6">Your enriched menu with {menuItems.length} items has been saved.</p>
        <div className="flex gap-3 justify-center">
          <Button data-testid="export-csv-btn" onClick={exportCSV} variant="outline" className="border-stone-200">
            <Download className="w-4 h-4 mr-2" /> Export CSV
          </Button>
          <Button data-testid="new-menu-btn" onClick={onApprovalComplete} className="bg-[#C2410C] hover:bg-[#9A3412] text-white">
            Upload New Menu
          </Button>
        </div>
      </div>
    );
  }

  const pendingSuggestions = menuItems.reduce(
    (acc, item) => acc + (item.suggested_allergens?.length || 0) + (item.suggested_dietary_tags?.length || 0), 0
  );

  return (
    <div className="space-y-4" data-testid="approval-view">
      {/* Header */}
      <div className="p-4 rounded-xl border border-stone-200 bg-white shadow-sm flex items-center justify-between">
        <div>
          <h2 className="text-xl tracking-tight font-semibold text-stone-900 font-['Outfit']">
            Review & Approve
          </h2>
          <p className="text-sm text-stone-500 mt-0.5">
            {menuItems.length} items | {pendingSuggestions > 0 && <span className="text-amber-600 font-medium">{pendingSuggestions} AI suggestions pending</span>}
            {pendingSuggestions === 0 && <span className="text-[#16A34A]">All reviewed</span>}
          </p>
        </div>
        <div className="flex gap-2">
          <Button data-testid="approve-all-btn" onClick={approveAll} variant="outline" size="sm"
            className="text-[#16A34A] border-[#16A34A]/30 hover:bg-[#16A34A]/10">
            <Check className="w-3 h-3 mr-1" /> Accept All
          </Button>
          <Button data-testid="export-csv-before-approve-btn" onClick={exportCSV} variant="outline" size="sm" className="border-stone-200">
            <Download className="w-3 h-3 mr-1" /> CSV
          </Button>
        </div>
      </div>

      {/* Full Spreadsheet Table */}
      <div className="rounded-xl border border-stone-200 bg-white shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs" data-testid="approval-table">
            <thead className="sticky top-0 z-10">
              <tr className="bg-stone-50 border-b border-stone-200">
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 w-8">#</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 min-w-[80px]">Category</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 min-w-[120px]">Name</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 min-w-[180px]">Description</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 w-[60px]">Price</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 min-w-[200px]">Allergens</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 min-w-[160px]">Dietary Tags</th>
                <th className="text-left px-2 py-2.5 font-semibold uppercase tracking-wider text-stone-500 min-w-[100px]">Ingredients</th>
              </tr>
            </thead>
            <tbody>
              {pagedItems.map((item, idx) => {
                const globalIdx = page * ITEMS_PER_PAGE + idx;
                return (
                  <tr key={item.id} className="border-b border-stone-100 hover:bg-stone-50/50 transition-colors align-top"
                    data-testid={`approval-row-${globalIdx}`}>
                    <td className="px-2 py-2 text-stone-400">{globalIdx + 1}</td>
                    <td className="px-2 py-2 text-stone-600">{item.category}</td>
                    <td className="px-2 py-2 font-medium text-stone-900">{item.name}</td>
                    <td className="px-2 py-2 text-stone-600 max-w-[200px]">
                      <span className="line-clamp-2">{item.description}</span>
                    </td>
                    <td className="px-2 py-2 text-stone-800 font-medium whitespace-nowrap">{item.price}</td>
                    {/* Allergens column */}
                    <td className="px-2 py-2">
                      <div className="flex flex-wrap gap-1">
                        {/* Confirmed allergens (green) */}
                        {item.allergens?.map(a => (
                          <span key={`c-${a}`} className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-medium bg-red-100 text-red-800">
                            {a}
                            <button onClick={() => removeConfirmedAllergen(item.id, a)}
                              className="ml-0.5 text-red-400 hover:text-red-700">
                              <X size={9} />
                            </button>
                          </span>
                        ))}
                        {/* AI suggested allergens (ORANGE with cross) */}
                        {item.suggested_allergens?.map(a => (
                          <span key={`s-${a}`} className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-medium bg-orange-100 text-orange-800 border border-orange-200">
                            {a}
                            <button onClick={() => approveAllergen(item.id, a)} title="Approve"
                              className="ml-0.5 text-green-600 hover:text-green-800">
                              <Check size={9} />
                            </button>
                            <button onClick={() => removeAllergen(item.id, a)} title="Reject"
                              className="text-orange-500 hover:text-red-600">
                              <X size={9} />
                            </button>
                          </span>
                        ))}
                      </div>
                    </td>
                    {/* Dietary Tags column */}
                    <td className="px-2 py-2">
                      <div className="flex flex-wrap gap-1">
                        {/* Confirmed tags (green) */}
                        {item.dietary_tags?.map(t => (
                          <span key={`c-${t}`} className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-medium bg-green-100 text-green-800">
                            {t}
                            <button onClick={() => removeConfirmedDietaryTag(item.id, t)}
                              className="ml-0.5 text-green-400 hover:text-red-600">
                              <X size={9} />
                            </button>
                          </span>
                        ))}
                        {/* AI suggested tags (ORANGE with cross) */}
                        {item.suggested_dietary_tags?.map(t => (
                          <span key={`s-${t}`} className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded text-[10px] font-medium bg-orange-100 text-orange-800 border border-orange-200">
                            {t}
                            <button onClick={() => approveDietaryTag(item.id, t)} title="Approve"
                              className="ml-0.5 text-green-600 hover:text-green-800">
                              <Check size={9} />
                            </button>
                            <button onClick={() => removeDietaryTag(item.id, t)} title="Reject"
                              className="text-orange-500 hover:text-red-600">
                              <X size={9} />
                            </button>
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-2 py-2 text-stone-600 max-w-[120px]">
                      <span className="line-clamp-2">{item.ingredients}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-2">
          <p className="text-xs text-stone-500">
            Page {page + 1} of {totalPages} ({menuItems.length} items)
          </p>
          <div className="flex gap-1">
            <Button variant="outline" size="sm" onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
              className="h-7 px-2" data-testid="prev-page-btn">
              <ChevronLeft size={14} />
            </Button>
            {Array.from({ length: Math.min(totalPages, 5) }, (_, i) => (
              <Button key={i} variant={page === i ? "default" : "outline"} size="sm" onClick={() => setPage(i)}
                className={`h-7 w-7 text-xs ${page === i ? "bg-[#C2410C] text-white" : ""}`}>
                {i + 1}
              </Button>
            ))}
            <Button variant="outline" size="sm" onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page === totalPages - 1}
              className="h-7 px-2" data-testid="next-page-btn">
              <ChevronRight size={14} />
            </Button>
          </div>
        </div>
      )}

      {/* Final Approve Button */}
      <div className="p-4 rounded-xl border border-stone-200 bg-white shadow-sm flex items-center justify-between">
        <p className="text-sm text-stone-600">
          <span className="font-medium text-stone-800">{menuItems.length}</span> items
          {pendingSuggestions > 0 && <span className="text-amber-600 ml-2">({pendingSuggestions} pending)</span>}
        </p>
        <Button data-testid="final-approve-btn" onClick={finalApprove} disabled={approving}
          className="bg-[#C2410C] hover:bg-[#9A3412] text-white px-6">
          {approving ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <CheckCircle2 className="w-4 h-4 mr-2" />}
          Approve & Save Menu
        </Button>
      </div>
    </div>
  );
}
