"""Execute the generated Activity's real dispatch method with a host Java harness."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from test_keyboard_launcher import KeyboardLauncher

@unittest.skipUnless(shutil.which('javac'), 'JDK required; executed in Android CI')
class DispatchBehavior(unittest.TestCase):
    def test_modal_keys_own_complete_gesture_and_leave_ime_alone(self):
        generated = KeyboardLauncher().patch('GameActivity')
        start = generated.index('    private final java.util.concurrent.atomic.AtomicInteger')
        method = generated.index('    @Override public boolean dispatchKeyEvent')
        brace = generated.index('{', method)
        depth = 1
        end = brace + 1
        while depth:
            depth += (generated[end] == '{') - (generated[end] == '}')
            end += 1
        body = generated[start:end]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'android/view').mkdir(parents=True)
            (root/'android/view/KeyEvent.java').write_text('''package android.view;
public class KeyEvent {
 public static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_D=32,KEYCODE_C=31,KEYCODE_S=47,KEYCODE_ESCAPE=111,KEYCODE_W=51,KEYCODE_Q=45,KEYCODE_O=43,KEYCODE_N=42,FLAG_SOFT_KEYBOARD=2;
 int key,action,repeat,flags; boolean modified; boolean ctrl; public boolean shift,alt;
 public KeyEvent(int k,int a,int r,boolean m,int f){key=k;action=a;repeat=r;modified=m;flags=f;ctrl=m;}
 public int getKeyCode(){return key;} public int getAction(){return action;}
 public int getRepeatCount(){return repeat;} public int getFlags(){return flags;}
 public boolean hasNoModifiers(){return !modified;} public boolean isSystem(){return false;}
 public boolean isCtrlPressed(){return ctrl;} public boolean isShiftPressed(){return shift;}
 public boolean isAltPressed(){return alt;} public boolean isMetaPressed(){return false;}
}''')
            (root/'Harness.java').write_text('''import android.view.KeyEvent;
class Parent { int forwarded=0; public boolean dispatchKeyEvent(KeyEvent e){forwarded++;return false;}
 public boolean onKeyDown(int c,KeyEvent e){forwarded++;return false;} public boolean onKeyUp(int c,KeyEvent e){forwarded++;return false;} }
public class Harness extends Parent {
 boolean imeWanted=true; int hides=0; void imeHide(){hides++;imeWanted=false;} void artcraftRestoreCanvasFocus(){}\n void runOnUiThread(Runnable r){r.run();}
''' + body + '''
 static KeyEvent event(int k,int a,int r,boolean m,int f){return new KeyEvent(k,a,r,m,f);}
 static void check(boolean b){if(!b) throw new AssertionError();}
 static void shortcut(Harness h,int code,boolean shift,boolean alt,int expected){
  KeyEvent down=event(code,0,0,true,0); down.shift=shift; down.alt=alt;
  check(h.dispatchKeyEvent(down)); check(h.ecPollPhysicalShortcut()==expected);
  KeyEvent repeat=event(code,0,1,true,0); repeat.shift=shift; repeat.alt=alt;
  check(h.dispatchKeyEvent(repeat)); check(h.ecPollPhysicalShortcut()==0);
  // Modifier released before the letter: the matching key-up is still owned.
  check(h.dispatchKeyEvent(event(code,1,0,false,0)));
  check(h.ecPollPhysicalShortcut()==0);
 }
 public static void main(String[] args){
  Harness h=new Harness();
  h.dispatchKeyEvent(event(32,0,0,false,0)); check(h.forwarded==1); check(h.ecUnsavedDialog(true)==0);
  check(h.dispatchKeyEvent(event(32,0,0,false,0))); check(h.ecUnsavedDialog(true)==1);
  h.dispatchKeyEvent(event(32,0,1,false,0)); check(h.ecUnsavedDialog(true)==0);
  h.ecUnsavedDialog(false); h.dispatchKeyEvent(event(32,1,0,false,0)); check(h.forwarded==1);
  h.ecUnsavedDialog(true); h.dispatchKeyEvent(event(31,0,0,true,0)); check(h.forwarded==2); check(h.ecUnsavedDialog(true)==0);
  h.dispatchKeyEvent(event(47,0,0,false,2)); check(h.forwarded==3); check(h.ecUnsavedDialog(true)==0);
  h.dispatchKeyEvent(event(31,0,0,false,0)); check(h.ecUnsavedDialog(true)==2);
  h.dispatchKeyEvent(event(31,1,0,false,0)); h.dispatchKeyEvent(event(47,0,0,false,0)); check(h.ecUnsavedDialog(true)==3);
  check(h.dispatchKeyEvent(event(47,1,0,false,0)));
  check(!h.imeWanted && h.hides>=1);
  h.ecUnsavedDialog(false);
  check(h.dispatchKeyEvent(event(51,0,0,true,0)));
  check(h.ecPollPhysicalShortcut()==1);
  check(h.dispatchKeyEvent(event(51,0,1,true,0)));
  check(h.ecPollPhysicalShortcut()==0);
  check(h.dispatchKeyEvent(event(51,1,0,true,0)));
  check(h.dispatchKeyEvent(event(45,0,0,true,0)));
  check(h.ecPollPhysicalShortcut()==2);
  h.dispatchKeyEvent(event(45,1,0,true,0));
  check(h.ecPollPhysicalShortcut()==0);
  check(h.dispatchKeyEvent(event(51,0,0,false,0)));
  check(h.ecPollPhysicalShortcut()==0);
  shortcut(h,47,false,false,5);
  shortcut(h,47,true,false,3);
  shortcut(h,43,false,false,6);
  shortcut(h,42,false,true,7);
  shortcut(h,47,true,false,3);
 }
}''')
            compile_result = subprocess.run(['javac','android/view/KeyEvent.java','Harness.java'],cwd=root,capture_output=True,text=True)
            self.assertEqual(compile_result.returncode, 0, compile_result.stdout + compile_result.stderr)
            execution = subprocess.run(['java','-ea','Harness'],cwd=root,capture_output=True,text=True)
            self.assertEqual(execution.returncode, 0, execution.stdout + execution.stderr)
