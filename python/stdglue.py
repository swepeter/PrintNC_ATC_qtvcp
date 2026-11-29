# LinuxCNC 2.9.10 stdglue for M6 Rack ATC + Auto Tool Measurement

import emccanon
from interpreter import *
from emccanon import MESSAGE

throw_exceptions = 1


def change_prolog(self, **words):
    try:
        if self.params[5600] > 0.0:
            if self.params[5601] < 0.0:
                self.set_errormsg("Toolchanger hard fault %d" % int(self.params[5601]))
                return INTERP_ERROR
            print("change_prolog: Toolchanger soft fault %d" % int(self.params[5601]))

        if self.selected_pocket < 0:
            self.set_errormsg("M6: no tool prepared")
            return INTERP_ERROR
        if self.cutter_comp_side:
            self.set_errormsg("Cannot change tools with cutter radius compensation on")
            return INTERP_ERROR

        self.params["tool_in_spindle"] = self.current_tool
        self.params["selected_tool"] = self.selected_tool
        self.params["current_pocket"] = self.current_pocket
        self.params["selected_pocket"] = self.selected_pocket
        return INTERP_OK
    except Exception as e:
        self.set_errormsg("M6/change_prolog: %s" % e)
        return INTERP_ERROR


def change_epilog(self, **words):
    try:
        if not self.value_returned:
            r = self.blocks[self.remap_level].executing_remap
            self.set_errormsg(
                "the %s remap procedure %s did not return a value"
                % (r.name, r.remap_ngc if r.remap_ngc else r.remap_py)
            )
            yield INTERP_ERROR
            return

        if self.params[5600] > 0.0:
            if self.params[5601] < 0.0:
                self.set_errormsg("Toolchanger hard fault %d" % int(self.params[5601]))
                yield INTERP_ERROR
                return
            print("change_epilog: Toolchanger soft fault %d" % int(self.params[5601]))

        # Check return value BEFORE builtin_used so post-M6 probe errors still abort!
        if self.return_value <= 0.0:
            yield INTERP_EXECUTE_FINISH
            if self.return_value == -1:
                message = "Tool change failed: invalid pocket configuration or search velocity <= 0"
            elif self.return_value == -2:
                message = "Tool change failed: probe velocity <= 0"
            elif self.return_value == -3:
                message = "Tool change failed: probe contact failure or wrong machine units"
            else:
                message = "M6 aborted (return code %.1f)" % self.return_value
            self.set_errormsg(message)
            yield INTERP_ERROR
            return

        if self.blocks[self.remap_level].builtin_used:
            yield INTERP_OK
        else:
            self.selected_pocket = int(self.params["selected_pocket"])
            emccanon.CHANGE_TOOL(self.selected_pocket)
            self.current_pocket = self.selected_pocket
            self.selected_pocket = -1
            self.selected_tool = -1
            self.set_tool_parameters()
            self.toolchange_flag = True
            yield INTERP_EXECUTE_FINISH
    except Exception as e:
        self.set_errormsg("M6/change_epilog: %s" % e)
        yield INTERP_ERROR


def init_stdglue(self):
    self.sticky_params = dict()
