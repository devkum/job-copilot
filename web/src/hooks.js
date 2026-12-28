// Small helpers that the screens share. In React, a function whose name starts with "use" is called a hook:
// it lets a screen remember something, or do something when it appears.
import { createContext, useContext, useEffect, useState } from "react";
import { get } from "./api.js";

// What App.jsx offers to every screen: refresh, say, startTask and so on.
export const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

// Get data from the server, and get it again after every change (App counts changes in "version").
export function useData(address) {
  const { version } = useApp();
  const [answer, setAnswer] = useState({ address: null, data: null, problem: "" });

  useEffect(() => {
    let current = true; // turns false when a newer request replaces this one, so an old answer can't win
    get(address).then(
      (data) => current && setAnswer({ address, data, problem: "" }),
      (error) => current && setAnswer({ address, data: null, problem: error.message }),
    );
    return () => {
      current = false;
    };
  }, [address, version]);

  // Data of another address, such as the job that was open before, is not shown.
  return answer.address === address ? answer : { data: null, problem: "" };
}

// Run something that can fail, such as saving a form. Returns the problem to show and the function to run it with.
export function useAction() {
  const { refresh, say } = useApp();
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function act(work, done = "") {
    setProblem("");
    setBusy(true);
    try {
      await work();
      refresh();
      if (done) say(done);
      return true;
    } catch (error) {
      setProblem(error.message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { act, problem, busy };
}

// Set a remembered value from another screen, such as the stage the Tracker should show when it opens.
export const remember = (name, value) => sessionStorage.setItem(name, JSON.stringify(value));

// Like useState, but it survives going to another screen and reloading. The browser forgets it when the tab closes.
export function useRemembered(name, start) {
  const [value, setValue] = useState(() => {
    const saved = sessionStorage.getItem(name);
    return saved === null ? start : JSON.parse(saved);
  });
  function change(next) {
    remember(name, next);
    setValue(next);
  }
  return [value, change];
}

// The address after #, such as #/tracker/12/apply, says which screen is open. The Back button then works too.
const readAddress = () => window.location.hash.replace(/^#\/?/, "").split("/");
export const go = (path) => {
  window.location.hash = "/" + path;
};
export function useAddress() {
  const [address, setAddress] = useState(readAddress);
  useEffect(() => {
    const changed = () => setAddress(readAddress());
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  return address;
}
