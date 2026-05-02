import React, { useState, useCallback } from "react";
import { useDropzone } from "react-dropzone";
import { Upload, FileText, Image, Globe, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toast } from "sonner";
import axios from "axios";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export default function UploadZone({ onUploadComplete }) {
  const [uploading, setUploading] = useState(false);
  const [urlInput, setUrlInput] = useState("");
  const [activeTab, setActiveTab] = useState("file"); // file or url

  const onDrop = useCallback(async (acceptedFiles) => {
    if (acceptedFiles.length === 0) return;
    const file = acceptedFiles[0];
    await uploadFile(file);
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'image/*': ['.png', '.jpg', '.jpeg', '.webp'],
      'application/pdf': ['.pdf'],
      'text/csv': ['.csv'],
    },
    maxFiles: 1,
    disabled: uploading,
  });

  const uploadFile = async (file) => {
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      
      const response = await axios.post(`${API}/menu/upload`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      
      toast.success("Menu uploaded successfully!");
      onUploadComplete(response.data.session_id, file.name);
    } catch (error) {
      toast.error("Upload failed. Please try again.");
      console.error("Upload error:", error);
    } finally {
      setUploading(false);
    }
  };

  const uploadUrl = async () => {
    if (!urlInput.trim()) {
      toast.error("Please enter a valid URL");
      return;
    }
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("url", urlInput.trim());
      formData.append("source_type", "url");
      
      const response = await axios.post(`${API}/menu/upload`, formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      
      toast.success("URL submitted successfully!");
      onUploadComplete(response.data.session_id, urlInput.trim());
    } catch (error) {
      toast.error("URL submission failed. Please try again.");
      console.error("URL upload error:", error);
    } finally {
      setUploading(false);
    }
  };

  const getFileIcon = (type) => {
    switch(type) {
      case 'pdf': return <FileText className="w-5 h-5" />;
      case 'image': return <Image className="w-5 h-5" />;
      default: return <Upload className="w-5 h-5" />;
    }
  };

  return (
    <div className="p-6 rounded-xl border border-stone-200 bg-white shadow-sm" data-testid="upload-zone-container">
      {/* Tab Switcher */}
      <div className="flex gap-2 mb-6">
        <button
          data-testid="tab-file-upload"
          onClick={() => setActiveTab("file")}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            activeTab === "file"
              ? "bg-[#C2410C] text-white"
              : "bg-stone-100 text-stone-600 hover:bg-stone-200"
          }`}
        >
          <span className="flex items-center gap-2">
            <Upload size={16} />
            File Upload
          </span>
        </button>
        <button
          data-testid="tab-url-input"
          onClick={() => setActiveTab("url")}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            activeTab === "url"
              ? "bg-[#C2410C] text-white"
              : "bg-stone-100 text-stone-600 hover:bg-stone-200"
          }`}
        >
          <span className="flex items-center gap-2">
            <Globe size={16} />
            Website URL
          </span>
        </button>
      </div>

      {/* File Upload Zone */}
      {activeTab === "file" && (
        <div
          {...getRootProps()}
          data-testid="dropzone"
          className={`border-2 border-dashed rounded-xl p-12 text-center cursor-pointer transition-all duration-200 ${
            isDragActive
              ? "border-[#C2410C] bg-orange-50"
              : "border-stone-300 bg-stone-50 hover:bg-stone-100 hover:border-stone-400"
          } ${uploading ? "opacity-50 pointer-events-none" : ""}`}
        >
          <input {...getInputProps()} data-testid="file-input" />
          <div className="flex flex-col items-center gap-4">
            {uploading ? (
              <Loader2 className="w-12 h-12 text-[#C2410C] animate-spin" />
            ) : (
              <div className="w-16 h-16 bg-[#C2410C]/10 rounded-full flex items-center justify-center">
                <Upload className="w-8 h-8 text-[#C2410C]" />
              </div>
            )}
            <div>
              <p className="text-base font-medium text-stone-800">
                {isDragActive ? "Drop your menu here" : "Drag & drop your menu file"}
              </p>
              <p className="text-sm text-stone-500 mt-1">
                or click to browse. Supports PDF, Images (PNG, JPG, WebP), and CSV
              </p>
            </div>
            <div className="flex gap-3 mt-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-stone-100 text-stone-600">
                <FileText size={12} /> PDF
              </span>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-stone-100 text-stone-600">
                <Image size={12} /> Image
              </span>
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-stone-100 text-stone-600">
                <FileText size={12} /> CSV
              </span>
            </div>
          </div>
        </div>
      )}

      {/* URL Input */}
      {activeTab === "url" && (
        <div className="space-y-4" data-testid="url-input-section">
          <div className="flex gap-3">
            <div className="flex-1">
              <Input
                data-testid="url-input-field"
                type="url"
                placeholder="https://restaurant.com/menu"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                className="h-12 text-sm border-stone-200 focus:ring-[#C2410C] focus:border-[#C2410C]"
                disabled={uploading}
              />
            </div>
            <Button
              data-testid="submit-url-btn"
              onClick={uploadUrl}
              disabled={uploading || !urlInput.trim()}
              className="h-12 px-6 bg-[#C2410C] hover:bg-[#9A3412] text-white"
            >
              {uploading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                "Submit"
              )}
            </Button>
          </div>
          <p className="text-xs text-stone-500">
            Enter the URL of your restaurant's online menu page. We'll scrape and extract the menu items automatically.
          </p>
        </div>
      )}
    </div>
  );
}
