import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import MenuIngestion from "@/pages/MenuIngestion";

function App() {
  return (
    <div className="App min-h-screen bg-[#FDFCF8]">
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<MenuIngestion />} />
        </Routes>
      </BrowserRouter>
      <Toaster position="top-right" />
    </div>
  );
}

export default App;
