import { Routes, Route } from "react-router-dom";
import Landing from "@/pages/Landing";
import Setup from "@/pages/Setup";
import Chat from "@/pages/Chat";
import Eval from "@/pages/Eval";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/setup" element={<Setup />} />
      <Route path="/chat/:sessionId" element={<Chat />} />
      <Route path="/eval" element={<Eval />} />
    </Routes>
  );
}
